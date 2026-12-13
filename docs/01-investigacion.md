# Investigación: control de PS4 en PC para Fortnite

Fecha: 12 de diciembre de 2026.

## Conclusión

Sí se puede. Hay dos caminos, y conviene probarlos en este orden:

1. **Directo.** El control se conecta sin ningún programa que lo disfrace. Según PCGamingWiki, Fortnite reconoce el DualShock 4 y muestra los botones de PlayStation.
2. **Control de PS4 virtual.** La app lee el control real y crea otro control de PS4 simulado, que es el que ve el juego. Solo hace falta si el camino directo falla o si se quieren cambiar botones.

La prueba del camino 1 decide cuánto hay que programar. **Aún no se ha hecho.**

## Por qué las apps conocidas se ven como Xbox

DS4Windows (versión de schmaldeo) lee el control de PS4 y le presenta al juego un control de Xbox 360. Por eso aparecen los botones A, B, X, Y.

La página `ds4-windows.com` ofrece otra app, **DS4Windows Nexus**. Es un proyecto pequeño y reciente. Su documentación dice que también puede crear un control de PS4 virtual. No hemos averiguado por qué falla en este equipo.

## Estado de las piezas

Datos consultados en GitHub el 12 de diciembre de 2026.

| Pieza | Para qué sirve | Estado | Licencia |
|---|---|---|---|
| ViGEmBus 1.22.0 | Crea controles virtuales de Xbox 360 y PS4 | Retirado en noviembre de 2023 | BSD-3 |
| VIIPER 0.10.0 | Crea controles virtuales de PS4, PS5, Xbox y otros | Activo, pero aún sin versión 1.0 | GPL-3.0; bibliotecas cliente MIT |
| usbip-win2 0.9.8.1 | Driver de Windows que necesita VIIPER | Activo | BSD-2 |
| HidHide 1.5.230 | Oculta el control real para que el juego no vea dos | Activo | MIT |
| DS4Windows (schmaldeo) 3.9.9 | App completa, salida Xbox 360 | Archivado en marzo de 2026 | GPL-3.0 |
| DS4Windows Nexus 1.0.2 | App completa basada en VIIPER | Activo, 19 estrellas | GPL-3.0 |

Notas:

- VIIPER simula un control de PS4 por USB con giroscopio, panel táctil, vibración y luz.
- VIIPER afirma que el driver de usbip-win2 está firmado. usbip-win2 también explica un modo de prueba para versiones sin firma de Microsoft. Antes de instalarlo hay que comprobar la firma del archivo concreto. No se debe activar el modo de prueba de Windows.
- Copiar código de un proyecto GPL-3.0 obliga a publicar la app con esa misma licencia.

## Este equipo

| Revisión | Resultado |
|---|---|
| Control | DualShock 4 de segunda versión (`054C:09CC`). Windows lo ha visto por USB y por Bluetooth. Ahora no está conectado |
| Bluetooth | Intel, funcionando |
| ViGEmBus | 1.22.0, instalado |
| HidHide | No aparece instalado |
| Steam | Abierto. Puede cambiar el control o duplicar los botones |
| Fortnite | No aparece instalado en Epic Games Launcher |
| Programación | Rust, Node y Visual Studio Build Tools instalados. No hay SDK de .NET |

## Fortnite: qué sabemos y qué no

| Pregunta | Respuesta | Confianza |
|---|---|---|
| ¿Reconoce el control de PS4 sin ayuda? | PCGamingWiki dice que sí, con botones de PlayStation. Una guía de Timesaver dice que no | Media: hay que probarlo |
| ¿Funciona igual por Bluetooth? | Sin fuente fiable | Por probar |
| ¿Prohíben los controles virtuales? | No se encontró una norma oficial que los permita ni que los prohíba | Baja |
| ¿Qué está prohibido? | Epic nombra Cronus Zen, Cronus Max y aparatos parecidos que modifican la entrada. Intentar saltarse el aviso puede causar expulsión permanente | Alta |

PCGamingWiki y la ayuda de Epic rechazaron la lectura automática (error 403). Lo citado de ellas viene del resumen del buscador.

El camino directo es el de menor riesgo, porque no pone nada entre el control y el juego.

## Prueba que decide el camino

1. Cerrar Steam por completo y cualquier app tipo DS4Windows.
2. Conectar el control con un cable USB que transmita datos, no solo carga.
3. Abrir Fortnite y mover el control en el menú.
4. Comprobar: ¿responde?, ¿muestra ✕ ○ □ △?, ¿vibra?
5. Repetir por Bluetooth. Para emparejar: mantener PS + Share hasta que la luz parpadee rápido.

| Resultado | Qué construir |
|---|---|
| Funciona por USB y Bluetooth | App ligera, sin control virtual |
| Solo funciona por USB | App con control virtual para Bluetooth |
| No funciona de ninguna forma | App con control virtual. Probar primero que Fortnite acepte ese control |

## Propuesta de app

**Versión 1, sin drivers nuevos**

- Detecta el control por USB y Bluetooth.
- Muestra en vivo botones, palancas, gatillos y batería.
- Prueba la vibración y cambia el color de la luz.
- Diagnostica: avisa si Steam u otra app está tomando el control.

**Versión 2, solo si la prueba lo pide**

- Control de PS4 virtual. Primer prototipo con ViGEmBus, que ya está instalado; VIIPER como opción a largo plazo porque sigue activo.
- HidHide para evitar el control doble.
- Cambio simple de botones, uno por uno.

**Tecnología:** Rust para leer el control y Tauri para la ventana. Las herramientas base ya están en el equipo y VIIPER publica una biblioteca para Rust.

**Fuera del proyecto:** macros, disparo automático, ayudas de puntería y cualquier técnica para ocultarse del antitrampas.

## Fuentes

- [DS4Windows Nexus, drivers](https://ds4-windows.com/drivers/) y [su código](https://github.com/emucores/DS4WindowsNexus)
- [ViGEmBus](https://github.com/nefarius/ViGEmBus) y [aviso de retiro](https://docs.nefarius.at/projects/ViGEm/End-of-Life/)
- [VIIPER](https://github.com/Alia5/VIIPER) y [su control de PS4 virtual](https://alia5.github.io/VIIPER/main/devices/dualshock4/)
- [usbip-win2](https://github.com/vadimgrn/usbip-win2)
- [HidHide](https://github.com/nefarius/HidHide)
- [DS4Windows de schmaldeo](https://github.com/schmaldeo/DS4Windows)
- [PCGamingWiki: Fortnite](https://www.pcgamingwiki.com/wiki/Fortnite) (solo resumen del buscador)
- [Epic: aviso de hardware restringido](https://www.epicgames.com/help/c-Category_Fortnite/c-Fortnite_PlayerBehavior/why-am-i-receiving-a-restricted-hardware-warning-in-fortnite-a000085371) (solo resumen del buscador)
- [Timesaver: control no funciona en Fortnite](https://timesaver.gg/blog/fortnite-controller-not-working-pc-fix) (sitio comercial, poco fiable)
