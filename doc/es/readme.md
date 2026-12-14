# Descargador de releases de GitHub

Complemento para NVDA que permite explorar y descargar las últimas releases y archivos de cualquier repositorio de GitHub.

## Características

- Busca releases indicando `propietario/repositorio` (por ejemplo, `nvaccess/nvda`) o pegando directamente la URL de GitHub.
- Guarda y abre repositorios favoritos.
- Permite incluir o excluir versiones preliminares (pre-releases).
- Muestra las notas de la versión, fecha de publicación y autor, además de permitir abrir la página de la release en el navegador.
- Al seleccionar un archivo descargable y pulsar **Enter**, la tecla de menú contextual o el botón **Opciones de descarga...**, abre un menú con 4 opciones:
  1. Descargar el archivo directamente desde el complemento (con barra de progreso y cancelación).
  2. Copiar el enlace de la descarga al portapapeles.
  3. Compartir el enlace (copiar mensaje completo, correo electrónico, WhatsApp o Telegram).
  4. Descargar el archivo mediante el navegador web predeterminado.
- Soporta un token personal de GitHub (opcional) para ampliar el límite de peticiones a la API o acceder a repositorios privados.

## Uso

1. Pulsa `NVDA+Alt+G` o abre **Menú NVDA -> Herramientas -> Descargador de releases de GitHub...**.
2. Escribe el repositorio (`propietario/repositorio` o URL de GitHub) y pulsa **Enter** o **Buscar releases**.
3. Recorre la lista de **Releases disponibles** con las flechas.
4. Muévete a **Archivos descargables** y pulsa **Enter**, la tecla Aplicaciones/`Shift+F10` o el botón **Opciones de descarga...** para elegir una de las 4 opciones.

Puedes cambiar el atajo de teclado desde **Menú NVDA -> Preferencias -> Gestos de entrada -> Descargador de releases de GitHub**.
