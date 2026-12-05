# Alertas de Funko en Telegram

GitHub Actions consulta [la categoría Funko Pop](https://www.chollometro.com/categorias/funkos) y las dos primeras páginas de [chollos nuevos](https://www.chollometro.com/nuevos) cada 30 minutos. En el listado general busca «Funko» o «Funkos» en el título. Cada aviso incluye el enlace a Chollometro y, si están disponibles, el precio y la tienda.

## Activar en GitHub

1. Sube el proyecto a la rama principal de un repositorio con GitHub Actions habilitado.
2. En **Settings → Secrets and variables → Actions → New repository secret**, guarda el token del bot como `TELEGRAM_BOT_TOKEN`.
3. Abre tu chat privado con el bot y envía `/start`. En tu terminal, ejecuta `python3 monitor.py --modo obtener_chat_id` e introduce el token cuando el programa te lo pida. Si ya conoces el ID del chat, puedes saltarte este paso.
4. Guarda el ID como otro secreto del repositorio, `TELEGRAM_CHAT_ID`.
5. Ejecuta el flujo en modo `avisos`. Si hay ofertas activas, la primera ejecución te enviará la más reciente. Desde entonces enviará las ofertas nuevas y guardará los IDs notificados en `estado.json` para evitar repetir avisos de la misma publicación. GitHub Actions necesita poder escribir ese archivo en la rama principal.

Puedes comprobar el listado desde **Run workflow → comprobar_fuente** o ejecutar `python3 monitor.py --modo comprobar_fuente`. Ambas opciones muestran hasta cinco ofertas y funcionan sin credenciales de Telegram.

La programación de GitHub Actions puede retrasarse. El monitor solo puede detectar las ofertas que aparezcan en las páginas consultadas durante una ejecución.
