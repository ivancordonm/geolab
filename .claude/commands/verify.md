---
description: Ejecuta la puerta de calidad del proyecto
---
Ejecuta `make verify`. Si falla, agrupa las causas y propone el arreglo mínimo;
no lo apliques salvo que $ARGUMENTS incluya "fix". Si pasa, resume los tests y
contrasta los criterios de aceptación de `features.json` con su cobertura, sin
suponer que un test existe o que cubre un criterio sin comprobarlo.
