# Política de seguridad

## Cómo informar de una vulnerabilidad

Usa el informe privado de GitHub: pestaña **Security** del repositorio, «Report a
vulnerability» ([enlace directo](https://github.com/nuncaeslupus/comparador-luz-gas/security/advisories/new)).
No abras un issue público ni envíes datos de facturas reales.

El proyecto lo mantiene una sola persona; se responde en cuanto es posible, sin plazo
garantizado.

## Versiones con soporte

Solo la última versión publicada en [PyPI](https://pypi.org/project/comparador-luz-gas/).

## Alcance

El paquete no guarda datos ni tiene caché propia: consulta la API pública de la CNMC y
lee en local el QR de las facturas que le pases. Los fallos de la API de la CNMC no son
de este proyecto.
