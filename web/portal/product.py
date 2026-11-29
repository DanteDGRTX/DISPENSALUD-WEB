PRODUCT_PARTS = [
    {"number": "01", "name": "Cuatro casillas", "detail": "Una asignación de persona y tratamiento por casilla. El retiro del contenido es manual."},
    {"number": "02", "name": "Sensores de acceso", "detail": "Cuatro sensores IR registran accesos. No cuentan pastillas ni confirman una toma."},
    {"number": "03", "name": "Pantalla y botones", "detail": "LCD, cuatro botones para silenciar, cuatro LED y buzzer para los recordatorios."},
    {"number": "04", "name": "ESP32 y batería", "detail": "ESP32 DevKit V1 con Wi-Fi y batería de litio. Sin motor ni medición de porcentaje de batería."},
]
PRODUCT_SPECS = [
    {"name": "Portal de cuidado", "detail": "Correo verificado, pacientes, tratamientos, planificación e historial manual por cuenta.", "status": "Disponible"},
    {"name": "Información compartida", "detail": "Firebase Authentication y Firestore, con las mismas rutas privadas por UID que Android.", "status": "Disponible"},
    {"name": "Cuatro casillas físicas", "detail": "Sensores, botones, LED, buzzer y retiro manual. No incorpora motor.", "status": "Requiere prueba con el equipo"},
    {"name": "Mi pastillero", "detail": "ID y clave, permisos familiares, cuatro luces, inventario estimado y eventos de acceso.", "status": "Disponible al vincular el equipo"},
    {"name": "Aplicación Android", "detail": "Aplicación Kotlin con Room y sincronización Firestore por cuenta.", "status": "Disponible"},
    {"name": "Energía", "detail": "Batería de litio como alimentación. No se ofrece autonomía garantizada ni lectura remota de su carga.", "status": "Sin telemetría de batería"},
]
GALLERY = [
    {"file": "pastillero-control.png", "name": "Tu pastillero, conectado", "caption": "Diseño ilustrativo de cuatro casillas. Entra a Mi pastillero para vincular tu equipo y controlar sus luces.", "control": True},
    {"file": "cuidado-hogar.jpg", "name": "Cuidado en casa", "caption": "Una experiencia para acompañar a la persona y su cuidador."},
]
