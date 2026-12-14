---
description: Desarrolla una feature del backlog
---
Lee AGENTS.md, CLAUDE.md, `claude-progress.md`, `features.json` y
`docs/ARCHITECTURE.md`; revisa `git status` y los últimos commits. Sigue
obligatoriamente el flujo full-dev-flow del proyecto.

Selecciona la feature indicada en $ARGUMENTS, o una in_progress, o la primera
pending cuyas dependencias estén done. Si no hay ninguna elegible, o hay
ambigüedades o decisiones bloqueantes, detente y consulta al usuario. No
inventes features. Una feature debe tener id, title, description, depends_on,
acceptance, tests, status y notes. No empieces otra feature automáticamente.

Marca in_progress; presenta un plan breve; escribe primero tests de aceptación,
comprobando que fallan por la razón correcta, e implementa lo mínimo. Ejecuta
`make verify`, revisa cada criterio y su test y realiza una revisión. Solo marca
done si están cubiertos y la verificación pasa. Actualiza notes y
`claude-progress.md` con resultados y siguiente paso; si hay bloqueos, regístralos
sin declarar done. No hagas commit ni push salvo petición explícita del usuario.
