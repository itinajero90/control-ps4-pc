# Control PS4

Programa para Windows que permite jugar con un control de PS4 (DualShock 4) **por Bluetooth** y **como control de PS4**, sin disfrazarlo de Xbox.

Algunos juegos, como Fortnite, no aceptan este control por Bluetooth normal. El programa lo lee por Bluetooth y lo presenta al juego como un control de PS4 por cable.

## Instalar

Necesitas Windows 10 u 11, Python 3.10 o superior de 64 bits y el driver ViGEmBus.

1. Haz doble clic en `Instalar Control PS4.cmd`.
2. Pulsa **Instalar**.
3. Abre **Control PS4** desde el menú Inicio.

No pide permisos de administrador, no descarga nada y no instala drivers. Para quitarlo, usa **Configuración > Aplicaciones**. Para actualizarlo, cierra el programa y ejecuta otra vez el instalador.

## Usar

1. Enciende el control con el botón **PS**.
2. Abre el juego. Puedes cerrar la ventana: el programa sigue funcionando en segundo plano.

No hay que pulsar nada: apenas el programa ve un control por Bluetooth, crea para él un control de PS4 por cable, que es el que ve el juego. Si algo falla (por ejemplo, falta ViGEmBus), la ventana lo explica y muestra el botón **Reintentar**.

Si apagas el control o se desconecta, el control virtual lo espera 60 segundos y luego se quita. Al encenderlo otra vez, se crea de nuevo.

### Varios controles y perfiles

- Cada control conectado aparece en la lista **Controles** como Control 1, Control 2, etc., y el juego recibe uno por cada uno. Los números siguen el orden de llegada: si solo hay uno conectado, siempre es el Control 1.
- Un perfil guarda el color de la luz y la fuerza de la vibración del juego (no, suave o normal). Elige un control en la lista y crea o cambia su perfil. El programa recuerda qué perfil usa cada control por su número de serie, aunque lo emparejes otra vez. Si el control no tiene uno válido, usa la dirección que le da Windows y puede perder el perfil al emparejarlo.
- Hasta 12 perfiles. Siempre queda al menos uno.

### En segundo plano

Al cerrar la ventana, Control PS4 sigue funcionando y muestra un icono junto al reloj de Windows (si no lo ves, búscalo en la flecha **^**).

- Clic en el icono: vuelve a abrir la ventana. También sirve abrirlo otra vez desde el menú Inicio.
- Clic derecho > **Salir**: lo cierra del todo. También puedes usar **Cerrar el programa del todo** en la ventana.

## Juegos de Steam: que no aparezca como Xbox

Steam Input convierte el control de PS4 en uno de Xbox antes de que el juego lo vea. Para evitarlo en un juego:

1. Cierra el juego.
2. En la biblioteca de Steam, haz clic derecho en el juego y abre **Propiedades > Controlador**.
3. Elige **Desactivar Steam Input**.
4. Con tu control encendido y Control PS4 abierto, abre el juego otra vez.

Para todos los juegos, desactiva Steam Input para controles de PlayStation en **Parámetros > Controlador**.

Límites:

- El juego debe aceptar controles de PS4. Si solo acepta Xbox, dejará de responder: vuelve a activar Steam Input en ese juego.
- Los dibujos de los botones dependen del juego. Puede funcionar y mostrar A, B, X, Y. Overwatch lo hace incluso con el control conectado por cable USB.
- Windows no siempre permite reservar el control real. Un juego que lea los dos controles podría recibir botones dobles.

## Antes de usarlo

El programa copia lo que pulsas, sin macros ni ayudas. Aun así, crea un control virtual. No encontramos una norma de Epic que lo permita o lo prohíba, y no hemos revisado las de otros juegos. Usarlo es decisión del jugador. Por cable USB, Fortnite no necesita este programa.

## Estado

Comprobado con un DualShock 4 real:

- Fortnite reconoce el control virtual como `DualShock4`, con el primer puente y con el programa instalado.
- El programa nuevo lee el control real por Bluetooth, incluso si otro programa ya lo tiene abierto.

- Overwatch (Steam) responde al control sin botones dobles, pero dibuja los botones de Xbox.

Pendiente de comprobar: la vibración y el color en vivo en el control real.

`Puente Bluetooth.cmd` es la primera versión, sin interfaz. Se conserva como respaldo hasta terminar esas pruebas.

## Desarrollo

```powershell
python test/test_programa.py
```

```powershell
python test/demo.py jugando
```

El segundo comando muestra la pantalla en `http://127.0.0.1:47850` con un control simulado.

- `programa/motor.py`: lectura, control virtual y convivencia con Steam.
- `programa/windows.py`: acceso a Bluetooth y a ViGEmBus.
- `programa/servidor.py`: une la pantalla con el motor. Solo acepta este equipo y exige una clave que cambia en cada inicio.
- `programa/bandeja.py`: icono junto al reloj, para que siga funcionando sin la ventana.
- `programa/ui/`: pantalla.
- `instalador/`: instalar y desinstalar.
- [Investigación y decisiones](docs/01-investigacion.md)

## Reglas del proyecto

- Sin macros, disparo automático ni ayudas de puntería.
- Sin intentar esconderse del sistema antitrampas.
- Sin desactivar protecciones de Windows.
- No se instala ningún driver sin avisar antes.
