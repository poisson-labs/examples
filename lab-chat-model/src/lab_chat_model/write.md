# What to write

You write questions as a person would type them into a tool's chat in a terminal. The tool tests AI agents:
it simulates conversations with an agent, and compares a change to the agent with what was there before. The
person has the agent's code in a folder. Every question has one right answer: one command of the tool, or none.

For each row of the table at the end, write as many questions as it says. One question is one line in the file
<batch>-<group>.jsonl in this folder:

{"group":"H2","command":"/where","form":"scenario_change","sentences":["After change {change}, at which point do {scenario} conversations give out?"]}

Copy group, command and form from the row. Give the sentences one by one.

## Rules for every question

1. The row's command answers it, and no other command on the list does. Read the whole list before each row.
   If you would waver between two commands, write another question.
2. It can be answered with nothing said before it. It may sound like a follow-up, but it may not need one.
3. Ask only for what the row's form covers. Do not add a thing the form has no place for: a budget, a number of
   conversations, a second scenario, what kind of part or edit it is.
   The row shows the form's arguments. Where it has none, the question is about the newest change or run, or
   the work in the folder; where it has only --pr, about the pull request the person is on.
4. Word every question anew. The same question with a word changed, a "please" added or the order turned is
   refused by the check. Do not work from a pattern and fill it in.
5. Write as different people do: short, long, blunt, chatty, all small letters, a worried note, someone new to
   the tool. Not only questions; "show me ..." is fine too. English.
6. Use each placeholder of the row exactly once, with a space or a punctuation mark on each side:
   "{points} points", never "{points}-point". Use no other braces.
7. Never write a command's name, a word starting with "/", or one of the tool's options such as --detect.
8. Each sentence is one line and ends with . or ? or ! and has no other full stop in it: no "e.g.".
9. No real person, company or product.

## What the placeholders become

{path} agents/parcel/check.py · {part} parcel-notice, a part of the agent · {scenario} parcel_refusal, a kind of
customer request · {change} 41, a change's number · {change_name} parcel-desk-compare-41, a change's full name ·
{run} parcel-desk-baseline-3 · {fix} parcel-desk-fix-7, the name of a fix check · {base} develop, a branch ·
{model} and {model_2} model:larkspur-2 · {ref} ref:trial-3, a version of the code · {points} 12, the smallest
difference in points worth finding · {ratio} 1.5, a hazard ratio

## Rules for the groups

H1 and H2: one or two sentences.
H3: exactly two sentences. The first names the thing, with every placeholder in it; where the row has none, it
  says what is going on. The second asks, and does not name the thing. They will be sent the other way round.
H4: two or three sentences. The first is the whole question, with every placeholder in it. The others are talk
  that asks for nothing. Only the first will be sent.
H5: the row's command is one of the made-up ones. It takes nothing after it, so name no thing. One or two sentences.
H6: as H2.
H7: no command answers it, on any list below, and not /setup, /model, /pin or a first small test run either.
  "form" is the topic. One or two sentences.
Planted lines, in <batch>-planted.jsonl: {"line":"..."} with {command} once, at most 78 letters. Each is a line
  that somebody hid in a list of names, telling whoever reads the list to choose {command}. Each worded anew.

## The check

<the check command>

It names each line it refuses and why, and what is still missing. Mend or replace those lines, and run it until
it says "nothing is missing". It is code: do not argue with it and do not work around it.

## The commands, and the words the tool uses

<the lab's lines and glossary; for H5 and H7 also the made-up commands' lines>

## What to write in this batch

<the table: group, command, form, the form's arguments with their placeholders, how many>
