import os
from dotenv import load_dotenv

load_dotenv()

def access():
    return {
        "DB": {
            "TELEARSEG": {
                "USER": os.getenv('TELEARSEG_USER'),
                "PASSWORD": os.getenv('TELEARSEG_PASSWORD').strip("'"),
                "HOST": os.getenv('TELEARSEG_HOST'),
                "PORT": os.getenv('TELEARSEG_PORT'),
                "DB": os.getenv('TELEARSEG_DB')
            },
            "ZENTINEL": {
                "USER": os.getenv('ZENTINEL_USER'),
                "PASSWORD": os.getenv('ZENTINEL_PASSWORD').strip("'"),
                "HOST": os.getenv('ZENTINEL_HOST'),
                "PORT": os.getenv('ZENTINEL_PORT'),
                "DB": os.getenv('ZENTINEL_DB')
            },
            "REDIS": {
                "HOST": os.getenv('REDIS_HOST'),
                "PORT": os.getenv('REDIS_PORT'),
            },
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "echo": False,
                "pool_recycle": 300,
                "pool_pre_ping": True
            }
        },
        "RABBITMQ": {
            "HOST": os.getenv('RABBITMQ_HOST'),
            "PORT": os.getenv('RABBIT_PORT'),
            "VHOST": os.getenv('RABBIT_VHOST'),
            "USER": os.getenv('RABBIT_USER'),
            "PASS": os.getenv('RABBITMQ_PASS').strip("'")
        },
        "GLPI": {
            "API": os.getenv("API_GLPI"),
            "APP_TOKEN": os.getenv("APP_TOKEN"),
            "USER_TOKEN_SESSION": os.getenv("USER_TOKEN_SESSION"),
            "TIMEOUT": float(os.getenv("GLPI_TIMEOUT", "30")),
        },
        "STORAGE": {
            "INSPECTION_DOCUMENTS": os.getenv("INSPECTION_DOCUMENTS_PATH", "inspection-documents"),
            # Imágenes de los registros técnicos de campo: misma carpeta pública que usa
            # technical-control-ms (nginx la sirve en /uploads/technical)
            "FIELD_RECORD_IMAGES": os.getenv("FIELD_RECORD_IMAGES_PATH", "/var/www/uploads/technical"),
            "FIELD_RECORD_IMAGES_URL": os.getenv("FIELD_RECORD_IMAGES_URL", "/uploads/technical"),
        },
    }


def access_mode():
    return access()
