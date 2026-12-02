# Bot de fila · BOM (Lali & Miranda!) en Quality Arena

Te avisa con alarma apenas se habilita la fila virtual y abre el show en una ventana por persona del grupo. Así cada uno entra a la **pre-fila** con su cuenta antes de las 12.

## Lo que averigüé

| | |
|---|---|
| Show | BOM (*Bailar o Morir*): Lali + Miranda! |
| Fecha | Sábado 20 de marzo de 2027, 22 h, Quality Arena (Av. Cruz Roja Argentina 200) |
| Venta | **Miércoles 2/12 a las 12:00**, en qualitycenter.com y en las boleterías de Quality |
| Precios | Campo $130.000 · Pullman A y B $150.000 (más cargo por servicio) |
| Cuotas | Tarjeta Cordobesa: 4 cuotas sin interés |
| Ticketera | EntradaUno (la misma del Movistar Arena), en `tickets.qualitycenter.com` |
| Demanda | Las 3 fechas del Movistar Arena se agotaron en menos de 3 horas |

### Cómo funciona la fila (esto es lo más importante)

Lo dice la propia página de la fila de la ticketera:

> "Si te unís a la pre-fila antes de que comience la venta, se te proporcionará un lugar aleatorio dentro de la fila cuando se inicie. Si te unís a la venta luego de que la pre-fila termine, entrarás a la fila en el último puesto."
>
> "No cierres ni refresques la página."

Qué significa:

1. **No gana el que entra a las 12:00:00 en punto.** El lugar se sortea entre todos los que entraron a la pre-fila antes de las 12. Entrar a las 11:30 o a las 11:59 da lo mismo. Si entrás a las 12:00:05, vas al final.
2. **Para entrar a la fila tenés que estar logueado**, y la página manda el mail de tu cuenta al pedir lugar. En la práctica, es **un lugar por cuenta**: abrir 10 pestañas con la misma cuenta no te da 10 lugares.
3. **No se sabe a qué hora abren la pre-fila.** La ticketera la habilita cuando quiere y a veces con poco margen. El bot vigila eso por vos.

### ¿Y LuckyQ, el link que pasaste?

LuckyQ es un bot de Telegram con licencia paga: genera lugares de fila en masa y se los reparte a los que pagan. En su propio canal reconocen que, cuando la ticketera ata el lugar al usuario, "son pocos los lugares que se pueden generar" y que esa restricción "te liquida".

Para copiarlo acá habría que usar cuentas de más o saltearse ese control de la ticketera, así que **no lo armé**:
- Es esquivar las protecciones del sitio.
- Le saca chances a otros fans: en un sorteo, cada lugar de más es una chance menos para el resto.
- La ticketera puede anular las compras y las cuentas.

Lo que sí se puede hacer, y es lo que hace este bot: que **cada persona del grupo** entre a la pre-fila con **su** cuenta. Así juntan varios lugares legítimos y el que saque el número más bajo compra para todos.

## Qué hace el bot

- Toma la hora del servidor de la fila, así no dependés del reloj de tu compu.
- Cada ~10 segundos mira la lista pública de funciones con fila. Es el mismo archivo que lee la página de la ticketera.
- **Cuando se habilita la fila, suena una alarma, aparece un aviso y se abre el show** en un navegador aparte para cada persona. Las ventanas se acomodan solas en la pantalla.
- **Plan B:** si a las 11:50 todavía no vio la fila, abre el show igual para que prueben "Comprar".
- Te recuerda lo importante: sesión iniciada, tarjeta a mano, no refrescar.

Lo que **no** hace: no compra solo, no resuelve captchas, no crea cuentas y no esquiva ningún control.

Un detalle técnico: la lista de funciones con fila pasa por un caché (CloudFront). Vi copias guardadas de más de una hora, así que si la ticketera no lo limpia al habilitar la fila, el aviso puede demorarse. Tu navegador usa esa misma copia, así que el bot avisa más o menos cuando la página empieza a mandarte a la fila. Por eso existe el plan B: si a las 11:50 no hubo aviso, probá "Comprar entradas" a mano.

## Plan para el miércoles 2/12

| Cuándo | Qué hacer |
|---|---|
| Ya mismo | Cada persona del grupo se crea una cuenta en tickets.qualitycenter.com con sus datos y confirma el mail. Arreglen quién compra para quién (cada compra tiene un máximo de entradas; se ve al elegir la cantidad). |
| 10:30 | Abrí el bot y elegí **1 (Preparar)**. En cada ventana, iniciá sesión con la cuenta de esa persona y dejala abierta. Los que estén en otro lado usan el celu, ya logueados. |
| 10:45 | Elegí **5 (Probar)** para escuchar la alarma. Después elegí **2 (Bot)** y dejalo corriendo con el volumen alto. |
| Cuando suena | En cada ventana: **Comprar entradas**, elegí la función del 20/3 y esperá a ver "Ahora estás en nuestra pre-fila". **No refresques.** Avisale al grupo por WhatsApp. |
| 12:00 | Se sortean los lugares y cada ventana muestra "número: N". **El número más bajo compra.** Los demás siguen en la fila como respaldo hasta que la compra esté confirmada. |
| Al entrar | Hay un reloj para terminar la compra: elegí rápido y pagá (con Cordobesa son 4 cuotas). |

Extra: la venta también es **en las boleterías de Quality**. Si alguien del grupo puede ir, es otra fila aparte.

## Cómo usarlo

### Windows

1. Bajá la carpeta `bot-fila-bom` entera.
2. Hacé doble clic en `INICIAR_EN_WINDOWS.bat`. Si no tenés Python, te ofrece instalarlo con winget (tarda 1 o 2 minutos).
3. En el menú:
   - **6** para poner los nombres, por ejemplo `Yo, Sofi, Nico`.
   - **1** para preparar las ventanas.
   - **5** para probar la alarma.
   - **2** para dejar el bot corriendo.

### Mac

Hacé doble clic en `iniciar_en_mac.command`. Si macOS no te deja, hacé clic derecho y elegí **Abrir**. Aparece el mismo menú.

### Desde la terminal

```
python fila_bom.py preparar   # un navegador por persona para iniciar sesión
python fila_bom.py bot        # espera la fila, avisa y abre el show
python fila_bom.py abrir      # abre el show ya mismo en todos los perfiles
python fila_bom.py reloj      # hora de la ticketera y estado de la fila
python fila_bom.py probar     # prueba la alarma (con --ventanas abre las ventanas)
```

Usa Chrome, Edge o Brave (o Firefox si no hay otro). Cada persona tiene su propio perfil, guardado en la carpeta de datos de tu usuario, así que la sesión queda iniciada aunque cierres la ventana. Ojo: la sesión puede vencer después de unas horas, y el bot te recuerda revisarla.

### Configuración (`config.json`)

- `personas`: una por integrante, cada uno con su cuenta (máximo 6).
- `id_funcion`: 0 avisa por cualquier función que habilite fila. Cuando sepas el `idFuncion` de BOM (aparece en la dirección al tocar Comprar), ponelo para que avise solo por esa.
- `abrir_igual_minutos_antes`: los minutos antes de la venta en que se activa el plan B (por defecto, 10).
- `intervalo_segundos`: cada cuánto mira la fila (mínimo 5).
- `navegador`: vacío para que lo busque solo, o la ruta a un navegador en particular.

## Preguntas rápidas

- **¿Me conviene entrar justo a las 12?** No, entrá antes. Si llegás cuando ya terminó la pre-fila, vas al último puesto.
- **¿Sirve refrescar?** No. La página de la fila dice "No cierres ni refresques la página".
- **¿Abro varias pestañas con mi cuenta?** No suma lugares, porque el lugar va con tu cuenta, y te podés pisar la sesión.
- **¿Hay una forma oficial de saltear la fila?** La página de la fila tiene un botón de **FastPass**, el acceso prioritario pago de EntradaUno. Si Quality lo ofrece para este show, es la vía legítima; no vi que lo hayan anunciado.
- **¿El bot puede hacer que me bloqueen?** Consulta muy poco: un archivo público cada ~10 s, lo mismo que hace la página. Además, no toca tu cuenta: la compra la hacés vos en un navegador común.
- **¿Funciona en el celu?** No, el bot es para la compu. Los del grupo que estén con el celu tienen que estar logueados de antemano; el que tiene el bot les avisa por WhatsApp.

## Fuentes

- [El Doce: fecha, venta y cuotas](https://eldoce.tv/show/2026/12/01/lali-y-miranda-llegan-a-cordoba-con-su-show-bailar-o-morir-cuando-donde-y-como-comprar-entradas/)
- [El Doce: precios](https://eldoce.tv/show/2026/12/01/los-precios-de-las-entradas-para-el-show-bailar-o-morir-de-lali-y-miranda-en-cordoba/)
- [Canal C](https://canalc.com.ar/bailar-o-morir-lali-y-miranda-ya-tienen-fecha-para-su-show-en-cordoba/)
- [Hoy Día Córdoba](https://hoydia.com.ar/espectaculos/bom-en-cordoba-laly-y-miranda/)
- [Página del show en Quality](https://qualitycenter.com/shows/bom/)
- La página de la fila de la ticketera (`tickets.qualitycenter.com/queue/`) y su código público, revisados el 2/12/2026
- [Canal de avisos de LuckyQ](https://t.me/s/LuckyQ_Avisos)
