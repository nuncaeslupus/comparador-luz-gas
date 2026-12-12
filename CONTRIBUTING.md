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

## Desarrollo seguro

- `ruff` ejecuta las reglas de seguridad de bandit (`S`); un `# noqa: S###` lleva siempre el motivo concreto de esa línea.
- `tests/test_fuzz_qr.py` (hypothesis, ~200 casos) lanza texto arbitrario a `desde_qr`, que solo puede devolver una `Factura` o lanzar `SinQR`.
- CI ejecuta OpenSSF Scorecard (`.github/workflows/scorecard.yml`) y acciones fijadas a SHA.
- Las vulnerabilidades se informan en privado, como describe [SECURITY.md](SECURITY.md).

## Licencia

Al contribuir aceptas que tu aportación se licencie bajo MIT, como el resto del proyecto.
