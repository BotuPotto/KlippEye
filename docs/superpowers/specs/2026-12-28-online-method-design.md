# The online method of the AI monitor: design

Asked by the owner on 28 Dec 2026, after `ml/try_decision.py` had tried Gemini Decision 2 on 24 judged prints.

## Aim

A person chooses how the print is watched:

- **Online AI**: a picture every minute goes to the service the person picked. It answers how likely the print is failing.
- **On the Raspberry**: motion detection and the local model, as today. They ask the online AI when they have a doubt, if
  the person allows it.

From the factory both only tell. Pausing or cancelling by itself stays the person's choice.

## What was measured

24 judged prints of the owner (10 failed, 14 good), one look a minute, Gemini Decision 2:

| Warns after | Failures caught | Good prints disturbed |
|---|---|---|
| one look from 90% | 9 of 10 | 1 of 14 |
| two looks from 90%, 20 s apart | 8 of 10 | 1 of 14 |

So the first look tells, and the second is only the condition for pausing or cancelling. On the six failures the local
model was never trained on, Decision caught 5 and the local model alone 1.

## Rules of the online method

1. One look every `ai_every` seconds (60, from 30 to 300), from the moment the real print starts. No motion detection, no
   local model, no rest after an alarm.
2. A look at or above the minimum confidence is an alarm: written in the alert history and told at once, never acted on.
   The minimum is automatic, 90% for Gemini Decision and 70% for the chat models, unless the person sets a number.
3. After 20 s a second look, on a new picture, by another service when there is one.
   - It agrees: the alarm is confirmed. The notifier pauses or cancels if the person switched that on; otherwise it says
     nothing more, the person already knows.
   - It does not: the verdict becomes CONTINUE, «not confirmed».
   - It could not be made: nothing changes, the next look tries again.
4. An alarm stays open until five looks in a row are fine. While it is open nobody is told again. An answer of the person
   («false alarm», «ignore») settles it: no automatic action follows.
5. A look that cannot be read is no look. When no service can answer (limit used up, no connection, key refused) the
   method «On the Raspberry» takes over, and gives the job back as soon as a service can answer.

## One question for every service

One picture, the same words for all. Gemini Decision answers with a probability and a kind; the chat services with a JSON
object that has the same two and a sentence. The code decides the action from the probability, the service does not: a
tangle, a blob or a detached part from 90% is a CANCEL, the rest a PAUSE. The numbers behind the words are in
`.claude/rules/ai-monitor.md`.

## Approaches considered

- A second service beside the monitor, only for the timed looks: simpler loop, but two programs reading the same camera,
  two alert histories and two sets of masks. Dropped.
- The timed look as one more trigger of today's flow: it would inherit the 90 s rest, the 120 s between two questions and
  the «confirm before telling» rule, all wrong here. Dropped.
- Chosen: the same loop, camera, service chain, second look and alert history, with a branch where the picture is judged.

## Left out

- The pace does not adapt to a service's daily limit: the page says how long a free plan lasts, and the local model takes
  over when it ends.
- No service is asked about layer shifts and warping any more: no judged picture shows one, so it could not be measured.
- After «false alarm» a real failure of the same print is told again only once five looks in a row were fine. The guide
  says to have a look oneself on a print the AI keeps getting wrong.
