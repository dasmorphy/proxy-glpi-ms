from io import BytesIO
from timeit import default_timer
import json
import re
from urllib.parse import parse_qsl, urlsplit

import connexion
from flask import Response, g, send_file
from flask.views import MethodView
from flask import request
from loguru import logger
from werkzeug.datastructures import Headers

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.uses_cases.internal_management_use_case import InternalManagementUseCase
from swagger_server.uses_cases.proxy_use_case import ProxyUseCase
from swagger_server.utils.transactions.transaction import generate_internal_transaction_id


class GlpiProxyView(MethodView):
    WRAPPED_BODY_HEADERS_TO_SKIP = {
        "connection",
        "content-encoding",
        "content-length",
        "content-type",
        "transfer-encoding",
    }

    def __init__(self):
        self.proxy_use_case = ProxyUseCase()
        self.internal_management_use_case = InternalManagementUseCase()

    def _proxy(self, method, endpoint):
        """Ejecuta el proxy y conserva sus headers en la respuesta estandar."""
        internal_process = (None, None)
        response = {}
        status_code = 500
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())

            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            response["internal_transaction_id"] = internal_transaction_id
            response["external_transaction_id"] = external_transaction_id
            message = f"start request: {method}, channel: {request.headers.get('channel')}"
            logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
            upstream_response = self.proxy_use_case.proxy(
                method=method,
                endpoint=endpoint,
                incoming_request=connexion.request,
                internal=getattr(g, "internal", None),
                external=getattr(g, "external", None),
            )
            response_headers = self._copy_upstream_headers(upstream_response)
            response["error_code"] = 0
            response_data = upstream_response.get_json()
            # if method.upper() == "GET" and self._is_ticket_collection_endpoint(endpoint):
                # response_data = self.internal_management_use_case.add_management_area_to_tickets(
                #     response_data,
                #     internal_transaction_id,
                #     external_transaction_id,
                # )
            response["data"] = []
            response["message"] = "Datos obtenidos correctamente"
            end_time = default_timer()
            logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                        internal=internal_transaction_id, external=request.headers.get('externalTransactionId'))
            status_code = 200
            return response, status_code, response_headers
        except Exception as ex:
            return CustomAPIException.check_exception(ex, method, internal_process)

    def _copy_upstream_headers(self, upstream_response):
        """Copia headers GLPI compatibles con el nuevo cuerpo JSON."""
        headers = Headers()
        for name, value in upstream_response.headers.to_wsgi_list():
            if name.lower() not in self.WRAPPED_BODY_HEADERS_TO_SKIP:
                headers.add(name, value)
        return headers

    @staticmethod
    def _is_ticket_collection_endpoint(endpoint):
        path = urlsplit(endpoint or "").path.strip("/")
        return path.casefold() == "ticket"

    def delete_glpi(self, endpoint, **kwargs):
        return self._proxy("DELETE", endpoint)

    def get_glpi(self, endpoint, **kwargs):
        return self._proxy("GET", endpoint)

    def post_glpi(self, endpoint, body=None, **kwargs):
        # El proxy usa los bytes originales para preservar JSON, formularios,
        # multipart y cualquier otro tipo de contenido.
        return self._proxy("POST", endpoint)

    @staticmethod
    def _parse_multipart_request():
        """Lee un multipart/form-data con los campos externalTransactionId,
        channel, data (JSON en texto) y files (archivos opcionales, repetibles)."""
        raw_data = request.form.get("data")
        try:
            data = json.loads(raw_data) if raw_data else {}
        except ValueError:
            raise CustomAPIException("El campo data debe ser un JSON válido", 400)
        if not isinstance(data, dict):
            raise CustomAPIException("El campo data debe ser un objeto", 400)

        return (
            request.form.get("externalTransactionId"),
            request.form.get("channel"),
            data,
            request.files.getlist("files"),
        )

    def _post_with_documents(self, function_name, post_method):
        internal_process = (None, None)
        response = {}
        status_code = 500
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id, channel, data, files = self._parse_multipart_request()
            internal_process = (internal_transaction_id, external_transaction_id)
            response["internal_transaction_id"] = internal_transaction_id
            response["external_transaction_id"] = external_transaction_id
            logger.info(
                f"start request: {function_name}, channel: {channel}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            post_method(
                data,
                internal_transaction_id,
                external_transaction_id,
                files=files,
            )
            response["error_code"] = 0
            response["message"] = "Registro creado correctamente"
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code

    def post_ticket_technical(self, body=None, **kwargs):
        """Guarda el ticket del area tecnica en la base de datos (multipart/form-data)."""
        return self._post_with_documents(
            "post_ticket_technical",
            self.internal_management_use_case.post_ticket_technical,
        )

    def _update_ticket_management(self, function_name, update_method):
        """Acepta JSON ({data, channel, externalTransactionId}) o
        multipart/form-data con los mismos campos más files: los documentos se
        agregan a los de la inspección."""
        internal_process = (None, None)
        response = {}
        status_code = 500
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            if connexion.request.is_json:
                body = connexion.request.get_json() or {}
                external_transaction_id = body.get("externalTransactionId")
                channel = body.get("channel")
                data = body.get("data")
                files = []
            else:
                external_transaction_id, channel, data, files = self._parse_multipart_request()
            internal_process = (internal_transaction_id, external_transaction_id)
            response["internal_transaction_id"] = internal_transaction_id
            response["external_transaction_id"] = external_transaction_id
            logger.info(
                f"start request: {function_name}, channel: {channel}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            update_method(
                data,
                internal_transaction_id,
                external_transaction_id,
                files=files,
            )
            response["error_code"] = 0
            response["message"] = "Registro actualizado correctamente"
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code

    def put_ticket_technical(self, body=None, **kwargs):
        return self._update_ticket_management(
            "put_ticket_technical",
            self.internal_management_use_case.update_ticket_technical,
        )

    def get_ticket_technical(self):
        internal_process = (None, None)
        function_name = "get_ticket_technical"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                headers = {k.lower(): v for k, v in request.headers.items()}
                results = self.internal_management_use_case.get_ticket_technical(headers, request.args, internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code


    def post_ticket_commercial(self, body=None, **kwargs):
        """Guarda el ticket del area comercial en la base de datos (multipart/form-data)."""
        return self._post_with_documents(
            "post_ticket_commercial",
            self.internal_management_use_case.post_ticket_commercial,
        )

    def put_ticket_commercial(self, body=None, **kwargs):
        return self._update_ticket_management(
            "put_ticket_commercial",
            self.internal_management_use_case.update_ticket_commercial,
        )

    def get_ticket_commercial(self):
        internal_process = (None, None)
        function_name = "get_ticket_commercial"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get(
                    'externalTransactionId'
                )
                internal_process = (
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = (
                    f"start request: {function_name}, "
                    f"channel: {request.headers.get('channel')}"
                )
                logger.info(
                    message,
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                headers = {k.lower(): v for k, v in request.headers.items()}
                results = self.internal_management_use_case.get_ticket_commercial(
                    headers,
                    request.args,
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(
                    f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code

    def download_ticket_commercial_excel(self, **kwargs):
        """Excel de los registros comerciales; mismos filtros que GET /register-commercial."""
        internal_process = (None, None)
        function_name = "download_ticket_commercial_excel"
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            headers = {k.lower(): v for k, v in request.headers.items()}
            content, name = self.internal_management_use_case.generate_ticket_commercial_excel(
                headers,
                request.args,
                internal_transaction_id,
                external_transaction_id,
            )
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            return send_file(
                BytesIO(content),
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                as_attachment=True,
                download_name=name,
            )
        except Exception as ex:
            return CustomAPIException.check_exception(ex, function_name, internal_process)


    def get_type_solution(self):
        internal_process = (None, None)
        function_name = "get_type_solution"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_type_solution(internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code


    def get_providers(self):
        internal_process = (None, None)
        function_name = "get_providers"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_providers(internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code


    def get_commercial_ticket_status(self):
        internal_process = (None, None)
        function_name = "get_commercial_ticket_status"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_commercial_ticket_status(internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code


    def get_commercial_origin(self):
        internal_process = (None, None)
        function_name = "get_commercial_origin"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_commercial_origin(internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code


    def get_ticket_financial(self):
        internal_process = (None, None)
        function_name = "get_ticket_financial"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = (f"start request: {function_name}, " f"channel: {request.headers.get('channel')}")
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                headers = {k.lower(): v for k, v in request.headers.items()}
                results = self.internal_management_use_case.get_ticket_financial(
                    headers,
                    request.args,
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code

    def post_ticket_financial(self, body=None, **kwargs):
        """Guarda la gestión del ticket del área financiera (multipart/form-data)."""
        return self._post_with_documents(
            "post_ticket_financial",
            self.internal_management_use_case.post_ticket_financial,
        )

    def put_ticket_financial(self, body=None, **kwargs):
        return self._update_ticket_management(
            "put_ticket_financial",
            self.internal_management_use_case.update_ticket_financial,
        )


    def generate_document_glpi(self, endpoint):
        """Descarga un documento de GLPI sin envolverlo en una respuesta JSON."""
        internal_process = (None, None)
        try:
            document_id = self._validate_document_download_endpoint(endpoint)
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())

            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            message = f"start request: GET, channel: {request.headers.get('channel')}"
            logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
            upstream_response = self.proxy_use_case.proxy(
                method="GET",
                endpoint=endpoint,
                incoming_request=connexion.request,
                internal=getattr(g, "internal", None),
                external=getattr(g, "external", None),
                include_request_query=False,
            )

            # GLPI ya devuelve el binario. Los errores se conservan para que
            # el frontend reciba el codigo original y no un archivo corrupto.
            if not 200 <= upstream_response.status_code < 300:
                return upstream_response

            end_time = default_timer()
            logger.info(
                f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )

            return self._as_download_response(upstream_response, document_id)
        except Exception as ex:
            return CustomAPIException.check_exception(
                ex,
                "generate_document_glpi",
                internal_process,
            )


    def download_inspection_document(self, id_document, inline=False, **kwargs):
        """Descarga (o muestra en el navegador con inline=true) un documento de inspección."""
        internal_process = (None, None)
        function_name = "download_inspection_document"
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            path, name, mimetype = self.internal_management_use_case.get_inspection_document(
                id_document,
                internal_transaction_id,
                external_transaction_id,
            )
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            return send_file(
                path,
                mimetype=mimetype,
                as_attachment=not inline,
                download_name=name,
            )
        except Exception as ex:
            return CustomAPIException.check_exception(ex, function_name, internal_process)

    def delete_inspection_document(self, id_document, **kwargs):
        """Elimina un documento de inspección (registro en BD y archivo en disco)."""
        internal_process = (None, None)
        function_name = "delete_inspection_document"
        response = {}
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            response["internal_transaction_id"] = internal_transaction_id
            response["external_transaction_id"] = external_transaction_id
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}, "
                f"id_document: {id_document}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            file_deleted = self.internal_management_use_case.delete_inspection_document(
                id_document,
                internal_transaction_id,
                external_transaction_id,
            )
            response["error_code"] = 0
            response["message"] = "Documento eliminado correctamente"
            response["data"] = {"id_document": id_document, "file_deleted": file_deleted}
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code

    def download_sale_quotation_pdf(self, id_quote, inline=False, **kwargs):
        """Genera el PDF de la proforma; con inline=true se muestra en el navegador."""
        internal_process = (None, None)
        function_name = "download_sale_quotation_pdf"
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            content, name = self.internal_management_use_case.generate_sale_quotation_pdf(
                id_quote,
                internal_transaction_id,
                external_transaction_id,
            )
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            return send_file(
                BytesIO(content),
                mimetype="application/pdf",
                as_attachment=not inline,
                download_name=name,
            )
        except Exception as ex:
            return CustomAPIException.check_exception(ex, function_name, internal_process)

    def get_sale_quotation_versions(self, id_quote, **kwargs):
        """Historial de versiones de la proforma (una por cada guardado con cambios)."""
        internal_process = (None, None)
        function_name = "get_sale_quotation_versions"
        response = {}
        status_code = 500
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            response["internal_transaction_id"] = internal_transaction_id
            response["external_transaction_id"] = external_transaction_id
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            response["data"] = self.internal_management_use_case.get_sale_quotation_versions(
                id_quote,
                internal_transaction_id,
                external_transaction_id,
            )
            response["error_code"] = 0
            response["message"] = "Datos obtenidos correctamente"
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex, function_name, internal_process
            )

        return response, status_code

    def download_sale_quotation_version_pdf(self, id_quote, version_number, inline=False, **kwargs):
        """PDF de una versión de la proforma; con inline=true se muestra en el navegador."""
        internal_process = (None, None)
        function_name = "download_sale_quotation_version_pdf"
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            content, name = self.internal_management_use_case.generate_sale_quotation_version_pdf(
                id_quote,
                version_number,
                internal_transaction_id,
                external_transaction_id,
            )
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            return send_file(
                BytesIO(content),
                mimetype="application/pdf",
                as_attachment=not inline,
                download_name=name,
            )
        except Exception as ex:
            return CustomAPIException.check_exception(ex, function_name, internal_process)

    def download_sale_quotation_word(self, id_quote, **kwargs):
        """Genera la proforma en Word (.docx), con el mismo contenido que el PDF."""
        internal_process = (None, None)
        function_name = "download_sale_quotation_word"
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            content, name = self.internal_management_use_case.generate_sale_quotation_word(
                id_quote,
                internal_transaction_id,
                external_transaction_id,
            )
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            return send_file(
                BytesIO(content),
                mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                as_attachment=True,
                download_name=name,
            )
        except Exception as ex:
            return CustomAPIException.check_exception(ex, function_name, internal_process)

    def download_sale_quotation_excel(self, id_quote, **kwargs):
        """Genera el Excel de la proforma con el detalle de costos y ganancias."""
        internal_process = (None, None)
        function_name = "download_sale_quotation_excel"
        try:
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = request.headers.get('externalTransactionId')
            internal_process = (internal_transaction_id, external_transaction_id)
            logger.info(
                f"start request: {function_name}, channel: {request.headers.get('channel')}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            content, name = self.internal_management_use_case.generate_sale_quotation_excel(
                id_quote,
                internal_transaction_id,
                external_transaction_id,
            )
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            return send_file(
                BytesIO(content),
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                as_attachment=True,
                download_name=name,
            )
        except Exception as ex:
            return CustomAPIException.check_exception(ex, function_name, internal_process)

    def assign_sales_user(self, body=None):
        internal_process = (None, None)
        function_name = "assign_sales_user"
        response = {}
        status_code = 500
        try:
            if connexion.request.is_json:
                body = connexion.request.get_json()  # noqa: E501
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = body.get("externalTransactionId")
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {body.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                self.internal_management_use_case.assign_sales_user(
                    body.get('data'),
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Asesor asignado correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code

    def approve_technical_inspection(self, body=None):
        internal_process = (None, None)
        function_name = "approve_technical_inspection"
        response = {}
        status_code = 500
        try:
            if connexion.request.is_json:
                body = connexion.request.get_json()  # noqa: E501
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = body.get("externalTransactionId")
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {body.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                self.internal_management_use_case.approve_technical_inspection(
                    body.get('data'),
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Inspección aprobada correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code

    def approve_support(self, body=None):
        return self._run_json_request(
            "approve_support",
            lambda data, internal, external: self.internal_management_use_case.approve_support(
                data, internal, external
            ),
            "Soporte aprobado correctamente",
            read_body=True,
        )

    def approve_ticket_commercial(self, body=None):
        internal_process = (None, None)
        function_name = "approve_ticket_commercial"
        response = {}
        status_code = 500
        try:
            if connexion.request.is_json:
                body = connexion.request.get_json()  # noqa: E501
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = body.get("externalTransactionId")
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {body.get('channel')}"
                logger.info(message,
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                self.internal_management_use_case.approve_ticket_commercial(
                    body.get('data'),
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Registro creado correctamente"
                end_time = default_timer()
                logger.info(
                    f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code


    def get_followup_commercial(self):
        internal_process = (None, None)
        function_name = "get_followup_commercial"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)                
                results = self.internal_management_use_case.get_followup_commercial(request.args, internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["data"] = results
                response["message"] = "Datos obtenidos correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)
            
        return response, status_code

    def get_inspection_technical(self):
        internal_process = (None, None)
        function_name = "get_inspection_technical"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                headers = {k.lower(): v for k, v in request.headers.items()}
                results = self.internal_management_use_case.get_inspection_technical(headers, request.args, internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code
    

    def new_followup_commercial(self, body=None):
        internal_process = (None, None)
        function_name = "new_followup_commercial"
        response = {}
        status_code = 500
        try:
            if connexion.request.is_json:
                body = connexion.request.get_json()  # noqa: E501
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = body.get("externalTransactionId")
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {body.get('channel')}"
                logger.info(message,
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                self.internal_management_use_case.new_followup_commercial(
                    body.get('data'),
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Seguimiento creado correctamente"
                end_time = default_timer()
                logger.info(
                    f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code


    def _run_json_request(self, function_name, action, message, read_body=False):
        """Ejecuta una operación de bodega con el formato de respuesta estándar.
        action recibe (data, internal, external) y su retorno va en data."""
        internal_process = (None, None)
        response = {}
        status_code = 500
        try:
            body = {}
            if read_body:
                if not connexion.request.is_json:
                    raise CustomAPIException("El cuerpo de la petición debe ser JSON", 400)
                body = connexion.request.get_json() or {}
            start_time = default_timer()
            internal_transaction_id = str(generate_internal_transaction_id())
            external_transaction_id = body.get("externalTransactionId") or request.headers.get('externalTransactionId')
            channel = body.get("channel") or request.headers.get('channel')
            internal_process = (internal_transaction_id, external_transaction_id)
            response["internal_transaction_id"] = internal_transaction_id
            response["external_transaction_id"] = external_transaction_id
            logger.info(
                f"start request: {function_name}, channel: {channel}",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            response["data"] = action(body.get("data"), internal_transaction_id, external_transaction_id)
            response["error_code"] = 0
            response["message"] = message
            end_time = default_timer()
            logger.info(
                f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code

    def get_project_materials(self, id_task):
        return self._run_json_request(
            "get_project_materials",
            lambda _, internal, external: self.internal_management_use_case.get_project_materials(
                id_task, internal, external
            ),
            "Datos obtenidos correctamente",
        )

    def post_material_delivery(self, body=None):
        return self._run_json_request(
            "post_material_delivery",
            lambda data, internal, external: {
                "id_history": self.internal_management_use_case.post_material_delivery(
                    data, internal, external
                )
            },
            "Entrega registrada correctamente",
            read_body=True,
        )

    def return_to_commercial(self, body=None):
        return self._run_json_request(
            "return_to_commercial",
            lambda data, internal, external: self.internal_management_use_case.return_to_commercial(
                data, internal, external
            ),
            "Registro devuelto a Comercial",
            read_body=True,
        )

    def return_to_technical(self, body=None):
        return self._run_json_request(
            "return_to_technical",
            lambda data, internal, external: self.internal_management_use_case.return_to_technical(
                data, internal, external
            ),
            "Registro devuelto a Técnica",
            read_body=True,
        )

    def post_provider(self, body=None):
        return self._run_json_request(
            "post_provider",
            lambda data, internal, external: {
                "id_provider": self.internal_management_use_case.post_provider(
                    data, internal, external
                )
            },
            "Proveedor registrado correctamente",
            read_body=True,
        )

    def get_pending_materials(self):
        return self._run_json_request(
            "get_pending_materials",
            lambda _, internal, external: self.internal_management_use_case.get_pending_materials(
                request.args, internal, external
            ),
            "Datos obtenidos correctamente",
        )

    def resolve_pending_material(self, id_pending_material, body=None):
        return self._run_json_request(
            "resolve_pending_material",
            lambda data, internal, external: {
                "id_equipment": self.internal_management_use_case.resolve_pending_material(
                    id_pending_material, data, internal, external
                )
            },
            "Material creado en el catálogo correctamente",
            read_body=True,
        )

    def get_followup_financial(self):
        internal_process = (None, None)
        function_name = "get_followup_financial"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)                
                results = self.internal_management_use_case.get_followup_financial(request.args, internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["data"] = results
                response["message"] = "Datos obtenidos correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)
            
        return response, status_code


    def new_followup_financial(self, body=None):
        internal_process = (None, None)
        function_name = "new_followup_financial"
        response = {}
        status_code = 500
        try:
            if connexion.request.is_json:
                body = connexion.request.get_json()  # noqa: E501
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = body.get("externalTransactionId")
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {body.get('channel')}"
                logger.info(message,
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                self.internal_management_use_case.new_followup_financial(
                    body.get('data'),
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Seguimiento creado correctamente"
                end_time = default_timer()
                logger.info(
                    f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id,
                    external=external_transaction_id,
                )
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(
                ex,
                function_name,
                internal_process,
            )

        return response, status_code


    def get_history_area(self, id_inspection):
        internal_process = (None, None)
        function_name = "get_history_area"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)                
                results = self.internal_management_use_case.get_history_area(id_inspection, internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["data"] = results
                response["message"] = "Datos obtenidos correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)
            
        return response, status_code


    def get_technical_material_changes(self, id_inspection):
        internal_process = (None, None)
        function_name = "get_technical_material_changes"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_technical_material_changes(
                    id_inspection, internal_transaction_id, external_transaction_id
                )
                response["error_code"] = 0
                response["data"] = results
                response["message"] = "Datos obtenidos correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code

    def get_inspection_materials(self):
        internal_process = (None, None)
        function_name = "get_inspection_materials"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_inspection_materials(request.args, internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["data"] = results
                response["message"] = "Datos obtenidos correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code


    def post_inspection_technical(self, body=None, **kwargs):
        """Guarda la inspeccion tecnica en la base de datos (multipart/form-data)."""
        return self._post_with_documents(
            "post_inspection_technical",
            self.internal_management_use_case.post_inspection_technical,
        )

    def get_dashboard(self):
        internal_process = (None, None)
        function_name = "get_dashboard"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_dashboard(request.args, internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code

    def get_project_activities(self):
        internal_process = (None, None)
        function_name = "get_project_activities"
        response = {}
        status_code = 500
        try:
            if connexion.request.headers:
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = request.headers.get('externalTransactionId')
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {request.headers.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                results = self.internal_management_use_case.get_project_activities(internal_transaction_id, external_transaction_id)
                response["error_code"] = 0
                response["message"] = "Datos obtenidos correctamente"
                response["data"] = results
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                            internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code

    def put_inspection_technical(self, id_inspection, body=None):
        internal_process = (None, None)
        function_name = "put_inspection_technical"
        response = {}
        status_code = 500
        try:
            if connexion.request.is_json:
                body = connexion.request.get_json()  # noqa: E501
                start_time = default_timer()
                internal_transaction_id = str(generate_internal_transaction_id())
                external_transaction_id = body.get("externalTransactionId")
                internal_process = (internal_transaction_id, external_transaction_id)
                response["internal_transaction_id"] = internal_transaction_id
                response["external_transaction_id"] = external_transaction_id
                message = f"start request: {function_name}, channel: {body.get('channel')}"
                logger.info(message, internal=internal_transaction_id, external=external_transaction_id)
                self.internal_management_use_case.update_inspection_technical(
                    id_inspection,
                    body.get('data'),
                    internal_transaction_id,
                    external_transaction_id,
                )
                response["error_code"] = 0
                response["message"] = "Registro actualizado correctamente"
                end_time = default_timer()
                logger.info(f"Fin de la transacción, procesada en : {end_time - start_time} milisegundos",
                    internal=internal_transaction_id, external=external_transaction_id)
                status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)

        return response, status_code


    @staticmethod
    def _validate_document_download_endpoint(endpoint):
        parsed_endpoint = urlsplit((endpoint or "").strip())
        match = re.fullmatch(
            r"Document/(\d+)",
            parsed_endpoint.path.strip("/"),
        )
        query = parse_qsl(parsed_endpoint.query, keep_blank_values=True)
        if (
            parsed_endpoint.scheme
            or parsed_endpoint.netloc
            or parsed_endpoint.fragment
            or match is None
            or query != [("alt", "media")]
        ):
            raise CustomAPIException(
                "El endpoint debe tener el formato Document/{id}?alt=media",
                400,
            )
        return match.group(1)

    @staticmethod
    def _as_download_response(upstream_response, document_id):
        response = Response(
            upstream_response.get_data(),
            status=upstream_response.status_code,
            content_type=upstream_response.headers.get(
                "Content-Type",
                "application/octet-stream",
            ),
        )
        for header_name in ("Cache-Control", "ETag", "Last-Modified"):
            if header_name in upstream_response.headers:
                response.headers[header_name] = upstream_response.headers[header_name]

        disposition = upstream_response.headers.get("Content-Disposition", "")
        if disposition.lower().startswith("inline"):
            disposition = "attachment" + disposition[6:]
        if not disposition.lower().startswith("attachment"):
            disposition = f'attachment; filename="document-{document_id}"'
        response.headers["Content-Disposition"] = disposition
        return response
