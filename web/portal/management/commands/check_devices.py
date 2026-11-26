"""Read-only deployment check; does not print users, tokens or credentials."""
from django.core.management.base import BaseCommand, CommandError
from portal.devices.domain import DeviceError
from portal.devices.store import client


class Command(BaseCommand):
    help = "Comprueba configuración y lectura de Firestore para los equipos, sin escribir datos."

    def handle(self, *args, **options):
        try:
            db = client()
            # Reading even an empty collection exercises the real ADC/IAM configuration.
            list(db.collection("pillboxes").limit(1).stream())
        except DeviceError as error:
            raise CommandError(str(error)) from None
        except Exception:
            raise CommandError(
                "No se pudo comprobar Firestore. Revisa ADC, proyecto, red y permisos del servicio. "
                "No publiques el archivo de credenciales."
            ) from None
        self.stdout.write(self.style.SUCCESS(
            "Integración activada y lectura de Firestore autorizada. "
            "Esta comprobación no prueba escritura, ESP32 ni conexión de extremo a extremo."
        ))
