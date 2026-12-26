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

## F04 — completada

Cónicas en el plano por comandos Ellipse(x,y,a,b,grados), Hyperbola(x,y,a,b,grados)
y Parabola(x,y,p,grados). Posición del centro o vértice, semiejes y distancia
focal explícitos. El SVG usa una elipse nativa, una Bézier cuadrática exacta
y dos ramas adaptativas para la hipérbola. Grafo TS/Python con ceros exactos
en direcciones cardinales, validación, persistencia JSON y scripts comprobados
con shared/fixtures/conics.json. make verify superado: 326 pruebas backend,
508 frontend, lint, tipos y build correctos.
Siguiente paso: /next-feature F05 (herramientas geométricas para cónicas).

## F05 — completada

Grupo «Intersecciones y cónicas» ampliado a nueve herramientas sin añadir un
botón. Elipse e hipérbola por focos y punto, parábola por foco y directriz.
Focos, ejes, directrices y cortes recta-cónica en la barra y por comandos.
Pruebas de concordancia TS/Python, tangencia en vértice rotado, degeneración
y recuperación, arrastre de focos, persistencia y deshacer. make verify:
338 pruebas backend y 541 frontend, lint, tipos y build correctos.
Siguiente paso: concretar el alcance de F06 (sólidos 3D y sus medidas).

## F06 — completada

Visor orbital para esfera, cilindro, cono y prisma rectangular, reutilizando
la malla del cubo. Área total y volumen con fórmulas y unidades en vivo.
Se restaura el último sólido válido desde geolab.solid.v1; el documento 2D
no cambia. Casos TS/Python en shared/fixtures/solids/measurements.json.
Prisma verificado en navegador, incluida la altura editada tras recargar.
make verify: 360 pruebas backend y 565 frontend, lint, tipos y build correctos.
Siguiente paso: concretar F07 (volumen mediante integración).

## Revisión del MCP — completada

Doce herramientas nuevas (cónicas y sus elementos, circunferencia con radio de
slider, homotecia por punto); create_homothety admite cualquier objeto
transformable. SVG, PNG y visor dibujan arcos, cónicas y funciones a partir de
app/geometry/curves.py, y listan medidas y sliders. El visor completa la
inicialización de MCP Apps. tools/list baja de 1,45 MB a 52 KB. Las herramientas
rechazan rectas y sliders degenerados, y validate_construction informa de los
objetos indefinidos. Verificado con un host simulado en Chrome, no en
Claude ni ChatGPT. Backend: 415 pruebas y lint correctos.
Pendiente: superficies, curvas de nivel, sólidos y edición de objetos por MCP.

## Edición y 3D por MCP — completada

Seis herramientas de edición en el registro (mover puntos, propiedades, slider,
función, razón de homotecia y borrado en cascada) y cinco independientes solo en
el MCP: evaluar y dibujar superficies, curvas de nivel, y medir y dibujar sólidos.
contours.py y surface.py portan los algoritmos de TypeScript; ambos comparten
shared/fixtures/functions/sampling.json. Exportaciones y visor respetan grosor y
tipo de trazo. Superficies y sólidos siguen fuera de GeometryDocument: F09.
