# Progreso del harness

El proyecto ya existía al crear este registro; no se han inferido features
históricas completadas. Las propuestas actuales se recogen en `features.json`.

## Backlog de ampliación matemática

Se han registrado F01–F10 como propuestas pendientes para funciones de dos
variables, superficies, curvas de nivel, cónicas, sólidos, volúmenes y sus
flujos de uso. Estado actual en features.json.
El proyecto ya dispone de un estudio de poliedros: se debe evaluar y reutilizar
lo existente antes de diseñar geometría 3D adicional. El alcance inicial de
integración es rectangular y numérico; ampliaciones requieren nuevas decisiones.

## F01 — completada

Contrato v1 para f(x,y) con parámetros, dominio cerrado, límites de complejidad
y muestreo. Evaluación en TS y Python sin alterar el documento 2D. Pruebas
compartidas de valores, errores y singularidades: 43 casos por entorno.
Revisión completada y tolerancias unificadas. make verify superado.
Siguiente paso: /next-feature F02 (malla y vista de superficies 3D).

## F02 — completada

Visor de superficies 3D independiente con cámara orbital, edición de expresión,
dominio y resolución. Conserva la construcción 2D; la superficie no se guarda.
Muestreo en Web Worker con sondeos de discontinuidades, no detección analítica.
Verificado en navegador con sin(x)*cos(y) y 1/x. make verify: 311 pruebas de
backend, 460 de frontend, lint, tipos y build correctos.
Siguiente paso: /next-feature F03 (curvas de nivel).

## F03 — completada

Curvas de nivel en el visor de superficies. Admite de 1 a 10 niveles decimales,
con leyenda y recálculo al editar función, dominio, resolución o niveles.
El worker valida cruces por bisección y sondea el punto de silla bilineal en
celdas ambiguas. Δx y Δy indican resolución, no error máximo; pueden omitirse
componentes o singularidades entre muestras. No se trazan áreas ni puntos aislados.
Verificado en navegador con x^2+y^2 (1,4,9) y 1/x (0). make verify superado:
311 pruebas backend, 487 frontend, lint, tipos y build correctos.
Siguiente paso: /next-feature F04 (cónicas en el plano).
