# Contribuir a comparador-luz-gas

> **Los issues son bienvenidos; de momento no se aceptan pull requests.** El proyecto lo
> mantiene una sola persona, que revisa y escribe cada cambio. Los PRs externos se cierran
> sin revisión. Si tienes un arreglo, descríbelo en un
> [issue](https://github.com/nuncaeslupus/comparador-luz-gas/issues/new/choose): un
> fragmento de código o un diff pegado ahí está bien, y se te citará si se usa. Problemas
> de seguridad: mira [SECURITY.md](SECURITY.md).

## Cómo informar de un error

Incluye el comando o la llamada exacta, la versión (`pip show comparador-luz-gas`) y el
resultado que esperabas. Si el fallo es al leer el QR de una factura, **no pegues datos
personales** (CUPS, dirección, consumos): descríbelos o sustitúyelos por valores inventados.

## Entorno de desarrollo (referencia)

```bash
make sync && make lint && make test
```

Python 3.12 o superior. `make test-live` consulta la API real de la CNMC.

## Licencia

Al contribuir aceptas que tu aportación se licencie bajo MIT, como el resto del proyecto.
