# Investigación: control de PS4 en PC para Fortnite

Fecha: 12 de diciembre de 2026.

## Conclusión

Sí se puede. Hay dos caminos, y conviene probarlos en este orden:

1. **Directo.** El control se conecta sin ningún programa que lo disfrace. Según PCGamingWiki, Fortnite reconoce el DualShock 4 y muestra los botones de PlayStation.
2. **Control de PS4 virtual.** La app lee el control real y crea otro control de PS4 simulado, que es el que ve el juego. Solo hace falta si el camino directo falla o si se quieren cambiar botones.

La prueba del camino 1 decide cuánto hay que programar. **Aún no se ha hecho.**

## Por qué las apps conocidas se ven como Xbox

DS4Windows (versión de schmaldeo) lee el control de PS4 y le presenta al juego un control de Xbox 360. Por eso aparecen los botones A, B, X, Y.

La página `ds4-windows.com` ofrece otra app, **DS4Windows Nexus**. Es un proyecto pequeño y reciente. Su documentación dice que también puede crear un control de PS4 virtual.

## Por qué no funcionaban en este equipo

El Control inteligente de aplicaciones de Windows está activo y bloquea programas sin una firma de confianza. El registro de Windows muestra estos bloqueos:

| Fecha | Archivo bloqueado |
|---|---|
| 9 de noviembre de 2026 | `DS4Windows.dll`, de DS4Windows Nexus |
| 9 de diciembre de 2026 | `ds4windows-3.5-installer.exe` |

La documentación de Nexus confirma que sus paquetes no están firmados.

La protección también bloqueó nuestro primer intento de app en Rust. No se desactivó ni se intentó evitar.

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
| Control inteligente de aplicaciones | Activo. Bloquea programas sin firma de confianza |
| Programación | Node funciona. Rust está instalado, pero Windows bloquea lo que compila |

## Fortnite: qué sabemos y qué no

| Pregunta | Respuesta | Confianza |
|---|---|---|
| ¿Reconoce el control de PS4 sin ayuda? | PCGamingWiki dice que sí, con botones de PlayStation. Una guía de Timesaver dice que no | Media: hay que probarlo |
| ¿Funciona igual por Bluetooth? | Sin fuente fiable | Por probar |
| ¿Prohíben los controles virtuales? | No se encontró una norma oficial que los permita ni que los prohíba | Baja |
| ¿Qué está prohibido? | Epic nombra Cronus Zen, Cronus Max y aparatos parecidos que modifican la entrada. Intentar saltarse el aviso puede causar expulsión permanente | Alta |

PCGamingWiki y la ayuda de Epic rechazaron la lectura automática (error 403). Lo citado de ellas viene del resumen del buscador.

El camino directo es el de menor riesgo, porque no pone nada entre el control y el juego.

## Resultado en Fortnite (12 de diciembre de 2026)

**Por Bluetooth no funciona.** Fortnite ve el control y lo descarta. Su registro dice: `was connected but will not be processed because it does not have an explict device configuration`.

Fortnite carga el complemento WinDualShock, que usa una biblioteca de Sony. En el foro de Epic, la cuenta `AxelR-EpicGames` explica que esa biblioteca acepta el DualShock 4 por USB o con el adaptador USB oficial de Sony, pero no por Bluetooth normal, y que Epic no puede cambiarlo.

| Opción sin cable | Se ve como PS4 | Nota |
|---|---|---|
| Puente propio con ViGEmBus | Sí | Fortnite lo registró como `DualShock4` el 12 de diciembre a las 19:42 |
| Adaptador USB inalámbrico oficial de Sony | Sí, según el foro | Sin control virtual. Hay que comprarlo |
| Steam Input | No, se ve como Xbox | No cumple el objetivo |

El puente es un programa de Python. Usa solo piezas firmadas que ya estaban instaladas: Python y ViGEmBus. No hace falta HidHide, porque Fortnite descarta el control real y no debería recibir botones dobles.

Fuente: [foro de Epic sobre DualShock 4 por Bluetooth](https://forums.unrealengine.com/t/windows-pc-bluetooth-dualshock4/2744950).

## Convivencia con Steam

El registro de Steam muestra que abre el control en cuanto aparece. Con el puente activo vería dos: el real y el virtual. Por eso el programa intenta abrir el real en exclusiva y, si Steam llegó antes, lo comparte y avisa.

En este equipo la exclusiva no se obtuvo, ni siquiera al activar con Steam cerrado: otro componente ya tenía abierto el control. No sabemos cuál. Con Steam abierto, su registro muestra los dos controles (`09cc` real y `05c4` virtual).

Para Overwatch (2357570) el registro dice `uses xinput : true`: Steam entrega al juego un control de Xbox. Se evita desactivando Steam Input en ese juego. PCGamingWiki indica que Overwatch admite botones de PlayStation; una prueba de DotEsports dice que reconoce el control, pero muestra los de Xbox. Falta comprobarlo.

Pruebas en Overwatch (12 de diciembre): el control responde y no hay botones dobles, pero se ven los dibujos de Xbox. Con Steam Input desactivado (`UseSteamControllerConfig` = 0) y el control real por cable USB siguen saliendo, así que lo más probable es que lo decida el juego. Durante la prueba por cable el control virtual seguía presente. La línea `uses xinput : true` aparece también con Steam Input desactivado: no sirve para saber si está activo.

Si algún juego recibe botones dobles, la solución sería HidHide, un driver que oculta el control real. No está instalado.

No se modifica la configuración de Steam. La lista `controller_blacklist` de `config.vdf` se descartó: no es oficial y hay usuarios que informan de que no siempre funciona.

## Decisión: un solo programa

La página de prueba con WebHID y Node se reemplazó por un programa en Python con ventana propia de Edge o Chrome. El instalador es un script y no un `.exe`, porque Windows bloquea los `.exe` sin firma de confianza.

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

**Versión 1, sin drivers nuevos (programada)**

App web local para Edge o Chrome. Usa WebHID, la función del navegador que lee controles con permiso del usuario.

- Muestra en vivo botones, palancas, gatillos, panel táctil y batería.
- Prueba la vibración y cambia el color de la luz.
- Indica si el navegador ve un control de PS4, uno de Xbox o ambos.

Límites: una página web no puede ver qué programas están abiertos ni crear controles virtuales.

**Versión 2, solo si la prueba lo pide**

- Control de PS4 virtual con ViGEmBus, que ya está instalado, o con VIIPER.

Se hizo como puente en Python, sin programa compilado propio. Solo si se quisiera un `.exe` haría falta firmarlo.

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
