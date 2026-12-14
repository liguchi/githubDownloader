# Descargador de releases de GitHub

Complemento para NVDA creado por Leo para buscar releases y descargar archivos de GitHub.

## Buscar y descargar

- Abrí el complemento con NVDA+Alt+G o desde el menú de NVDA → Herramientas → Descargador de releases de GitHub.
- Escribí propietario/repositorio, por ejemplo nvaccess/nvda, o pegá la URL del repositorio en GitHub. Pulsá Enter o elegí Buscar releases. El cuadro se abre vacío y las búsquedas no se guardan. Limpiar repositorio borra el texto y devuelve el foco al cuadro.
- Recorré Releases disponibles para consultar la versión, el tipo, la fecha de publicación y la cantidad de archivos. Consultá Notas de la versión o usá Abrir página de la release para verla en GitHub.
- Seleccioná un archivo en Archivos descargables y abrí Opciones de descarga. Podés descargarlo con indicación de progreso, copiar el enlace, compartirlo por correo, WhatsApp o Telegram (o copiar el mensaje completo), o descargarlo con el navegador.
- Usá Examinar para elegir la carpeta de destino. Abrir carpeta la abre en el momento. Abrir carpeta al finalizar la descarga la abre automáticamente. Cancelar descarga detiene una descarga en curso.

## Favoritos

- Con un repositorio en el cuadro, usá Guardar favorito o Quitar favorito. La lista aparece en Abrir favoritos. Seleccioná un repositorio y elegí Usar repositorio para cargarlo en el cuadro.
- Elegí Exportar favoritos para guardar la lista en un archivo JSON. El archivo contiene únicamente los nombres de los repositorios. El token de GitHub y las demás preferencias quedan fuera.
- Elegí Importar favoritos y seleccioná el archivo JSON. La importación agrega los nuevos repositorios al final de la lista y omite duplicados aunque tengan otras mayúsculas. Se conservan los favoritos existentes. Si el archivo tiene una entrada inválida, la lista queda intacta.

## Atajos de teclado

- NVDA+Alt+G abre el complemento. Podés cambiar el atajo en Menú NVDA → Preferencias → Gestos de entrada → Descargador de releases de GitHub.
- Tab y Mayús+Tab recorren los controles. Las flechas recorren las listas. Espacio activa el botón enfocado o cambia el estado de una casilla.
- Enter en el cuadro busca releases. Enter sobre una release va a sus archivos, si están disponibles. En un archivo, Enter, la tecla Aplicaciones o Mayús+F10 abre Opciones de descarga.
- En el menú de acciones de un archivo, 1 descarga, 2 copia el enlace, 3 lo comparte y 4 abre la descarga en el navegador.
- En la interfaz en español, Alt+S abre Favoritos, Alt+L limpia el cuadro y Alt+M abre este manual. Dentro de Favoritos, Alt+U usa el repositorio elegido, Alt+I importa y Alt+E exporta.
- Escape cierra el diálogo actual. Si cerrás la ventana principal durante una descarga, el complemento te pregunta si querés cancelarla.

## Otras opciones

- Incluir versiones preliminares agrega las pre-releases a los resultados.
- Token de API permite configurar o quitar un token personal de GitHub para ampliar el límite de consultas o acceder a repositorios que el token tenga permiso de consultar.
- Manual de usuario abre esta referencia, incluida también como ayuda del complemento.

## Lista de cambios

- 1.0.5 — Importación y exportación de favoritos en JSON, y manual bilingüe con atajos, opciones y lista de cambios.
- 1.0.4 — Los favoritos aparecen solo en Abrir favoritos. El cuadro de repositorio pasa a ser un campo de texto sin desplegable.
- 1.0.3 — El cuadro se abre vacío. Las búsquedas dejan de guardarse y se elimina el historial anterior si la configuración admite escritura.
- 1.0.2 — Al cerrar el aviso de formato inválido, el cuadro se limpia y recupera el foco.
- 1.0.1 — Se agregaron Abrir favoritos y Limpiar repositorio. Una respuesta 404 de GitHub borra la entrada rechazada.
- 1.0.0 — Versión original de Leo con búsqueda de releases, descargas, enlaces para compartir, favoritos y token de API opcional.
