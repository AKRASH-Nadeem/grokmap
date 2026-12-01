# Gemini CLI quiz transcript

A real Grok-map quiz run in Gemini CLI using gemini-3-pro-preview on 2026-11-30.

## Setup

Environment: Linux, Python 3.11.7, Grok-map 0.7.3, Gemini CLI using gemini-3-pro-preview.

The agent read the skill from this checkout at [`skills/grokmap/SKILL.md`](../../skills/grokmap/SKILL.md). No separate Copilot CLI was used.

From a Grok-map clone, install the package and skill, then create the demo:

```bash
python -m pip install -e .
npx skills add Aadithya-kl/grokmap
python scripts/make_demo.py /tmp/grokmap-demo
grokmap -C /tmp/grokmap-demo status
grokmap -C /tmp/grokmap-demo quiz
```

Before the quiz, `status` reported 85.5% comprehension debt: 218 AI-written lines, all unchecked.

## Quiz

The quiz brief selected four questions. The participant answered one at a time.

**Agent:** si el proveedor procesa un cobro pero la respuesta se pierde, ¿qué evita que el reintento lo cobre dos veces y de qué depende que esa protección funcione?

**Participant:**

> puede darse que el cobro se haga dos veces o que el cobro se haga pero no se registe que se hizo, es un error de concurrencia

**Grade: 0.5/1.** Bien visto: un timeout puede dejar incierto si el primer intento se cobró y un reintento podría duplicarlo. La solución del ejemplo identifica repetidos con una clave estable basada en la orden y el monto; para que funcione, el proveedor de pagos también debe respetar esa clave. No parece principalmente un error de concurrencia.

**Agent:** si el proveedor responde «monto inválido», ¿por qué repetir exactamente la misma solicitud no suele ayudar, mientras que un fallo temporal de red sí podría resolverse reintentando?

**Participant:**

> si devueve monto invalido, si toodo esta bien, implica que en realidad el porblema es de un tercero, que no tiene suficiente dinero en su cuenta, allos reintentos pasan mil veces mas rapido delo que una person apodria recibit la notificacion, oner mas dinero en su cuenta, etc, un reintento no ayudaria con eso a menos que ese reintentoto sea muy espacido, com varios dias

**Grade: 0.5/1.** Correcto que repetir muy rápido no arregla un problema que requiere un cambio, como actualizar datos o fondos. En este ejemplo, los errores de solicitud (por ejemplo, un monto inválido) se marcan como no reintentables; fallos de red y errores 5xx se consideran potencialmente temporales. El código no espera varios días ni distingue específicamente «fondos insuficientes».

**Agent:** al calcular el total, el ejemplo resta el cupón del subtotal antes de calcular el impuesto. ¿Qué problema podría aparecer si se calculara el impuesto sobre el subtotal original en vez del precio con descuento?

**Participant:**

> si fuera el caso, a la hora  de declarar los ingresos, habria una diferencia enorm, si los impuestos se hacensobre un monton mayor, y luego le aplicamos un descuento, primero pierde plata la empresa porque paga  impuestos de as, y despues, hay un problema fiscal porque figuraria que vos vendite un producto a x precio y pagas los impuestos de y lo que es un problema con el gobierno

**Grade: 1/1.** Sí: si el descuento reduce el precio sujeto a impuestos, calcularlos antes del descuento puede inflar el impuesto y crear diferencias contables o fiscales. El ejemplo usa esa regla simplificada; en un sistema real habría que confirmar el tratamiento de cada cupón según la normativa aplicable.

**Agent:** al verificar una firma digital, ¿por qué sería más seguro comparar de forma que la duración no dependa de cuántos caracteres coinciden, y qué tipo de ataque ayuda a dificultar?

**Participant:**

> ayuda a evitar timmit atacks, ya que si el itempo de procesado depende de la cantidad de caracteres correctos, nos da informacion d eque tan cerca esta la contrasela nuestra de la original

**Grade: 1/1.** Exacto: una comparación de duración constante reduce la información que un atacante podría inferir midiendo el tiempo, como cuántos caracteres de una firma coinciden.

**Score: 0.75** (the mean of 0.5, 0.5, 1, and 1).

## Record and result

The quiz brief's mark command was run with the participant's chosen identifier:

```bash
grokmap -C /tmp/grokmap-demo mark \
  src/shopcart/api/auth.py:1-30 \
  src/shopcart/api/routes.py:1-43 \
  src/shopcart/payments/client.py:1-77 \
  src/shopcart/pricing.py:1-42 \
  tests/test_pricing.py:1-8 \
  --score 0.75 --method quiz --who developer
```

Grok-map recorded 151 lines across five files. After the quiz, `status` reported 23.9% comprehension debt, with 157 AI-written lines understood and 61 still unchecked.

## Skill review

No skill misread or wording problem came up in this run. The brief gave the line ranges and exact mark command; the one-question-at-a-time and honest-grading instructions were followed.
