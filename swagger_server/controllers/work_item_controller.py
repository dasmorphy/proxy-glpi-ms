from timeit import default_timer

import connexion
from flask import request
from flask.views import MethodView
from loguru import logger

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.uses_cases.work_item_use_case import WorkItemUseCase
from swagger_server.utils.transactions.transaction import generate_internal_transaction_id


class WorkItemView(MethodView):
    """Tablero de trabajos (sección 9 de docs/logica-negocio.md).

    Los GET reciben el rol de la sesión en query params (role, user, user_id);
    los POST/PUT/DELETE con cuerpo, dentro de data."""

    def __init__(self):
        self.work_item_use_case = WorkItemUseCase()

    def _run(self, function_name, action, message, read_body=False):
        """Formato de respuesta estándar. action recibe (data, internal, external)."""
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
            external_transaction_id = body.get("externalTransactionId") or request.headers.get("externalTransactionId")
            channel = body.get("channel") or request.headers.get("channel")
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
            logger.info(
                f"Fin de la transacción, procesada en : {default_timer() - start_time} milisegundos",
                internal=internal_transaction_id,
                external=external_transaction_id,
            )
            status_code = 200
        except Exception as ex:
            response, status_code = CustomAPIException.check_exception(ex, function_name, internal_process)
        return response, status_code

    @staticmethod
    def _query_params():
        return request.args.to_dict()

    # ------------------------------------------------------------- consultas

    def get_work_item_catalogs(self, **kwargs):
        return self._run(
            "get_work_item_catalogs",
            lambda _, internal, external: self.work_item_use_case.get_catalogs(),
            "Datos obtenidos correctamente",
        )

    def get_work_items(self, **kwargs):
        return self._run(
            "get_work_items",
            lambda _, internal, external: self.work_item_use_case.get_work_items(
                self._query_params(), internal, external
            ),
            "Datos obtenidos correctamente",
        )

    def get_work_items_summary(self, **kwargs):
        return self._run(
            "get_work_items_summary",
            lambda _, internal, external: self.work_item_use_case.get_summary(
                self._query_params(), internal, external
            ),
            "Datos obtenidos correctamente",
        )

    def get_work_item(self, id_work_item, **kwargs):
        return self._run(
            "get_work_item",
            lambda _, internal, external: self.work_item_use_case.get_work_item(
                id_work_item, self._query_params(), internal, external
            ),
            "Datos obtenidos correctamente",
        )

    # --------------------------------------------------------------- acciones

    def post_work_item(self, body=None, **kwargs):
        return self._run(
            "post_work_item",
            lambda data, internal, external: self.work_item_use_case.create_work_item(data, internal, external),
            "Trabajo creado correctamente",
            read_body=True,
        )

    def put_work_item(self, id_work_item, body=None, **kwargs):
        return self._run(
            "put_work_item",
            lambda data, internal, external: self.work_item_use_case.update_work_item(
                id_work_item, data, internal, external
            ),
            "Trabajo actualizado correctamente",
            read_body=True,
        )

    def delete_work_item(self, id_work_item, **kwargs):
        return self._run(
            "delete_work_item",
            lambda _, internal, external: self.work_item_use_case.delete_work_item(
                id_work_item, self._query_params(), internal, external
            ),
            "Trabajo eliminado correctamente",
        )

    def change_work_item_status(self, id_work_item, body=None, **kwargs):
        return self._run(
            "change_work_item_status",
            lambda data, internal, external: self.work_item_use_case.change_status(
                id_work_item, data, internal, external
            ),
            "Estado actualizado correctamente",
            read_body=True,
        )

    def update_work_item_follow_up(self, id_work_item, body=None, **kwargs):
        return self._run(
            "update_work_item_follow_up",
            lambda data, internal, external: self.work_item_use_case.update_follow_up(
                id_work_item, data, internal, external
            ),
            "Seguimiento actualizado correctamente",
            read_body=True,
        )

    def update_work_item_checklist(self, id_work_item, body=None, **kwargs):
        return self._run(
            "update_work_item_checklist",
            lambda data, internal, external: self.work_item_use_case.update_checklist(
                id_work_item, data, internal, external
            ),
            "Checks de cierre actualizados correctamente",
            read_body=True,
        )

    def add_work_item_comment(self, id_work_item, body=None, **kwargs):
        return self._run(
            "add_work_item_comment",
            lambda data, internal, external: self.work_item_use_case.add_comment(
                id_work_item, data, internal, external
            ),
            "Comentario registrado correctamente",
            read_body=True,
        )

    def link_work_item_inspection(self, id_work_item, body=None, **kwargs):
        return self._run(
            "link_work_item_inspection",
            lambda data, internal, external: self.work_item_use_case.link_inspection(
                id_work_item, data, internal, external
            ),
            "Inspección vinculada correctamente",
            read_body=True,
        )

    def unlink_work_item_inspection(self, id_work_item, inspection_id, **kwargs):
        return self._run(
            "unlink_work_item_inspection",
            lambda _, internal, external: self.work_item_use_case.unlink_inspection(
                id_work_item, inspection_id, self._query_params(), internal, external
            ),
            "Inspección desvinculada correctamente",
        )
