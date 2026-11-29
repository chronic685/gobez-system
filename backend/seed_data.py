"""Seeds the database with ONE real course: 'Learning How to Learn & Think'
(the Grade 9-10 flagship named in the business plan) -- all 12 weekly
modules, each fully built out (lesson content, two chapter quizzes, an
assignment, and a module exam), plus the course's final exam. Also seeds
one demo account per role, with real login credentials (see the bottom of
this file) now that the API requires signing in.

This script only INSERTS data. It does not create tables: the schema comes
from the Alembic migrations, so run `alembic upgrade head` first (once per
database, and again after pulling a new migration).
"""
import os
import secrets
import sys
from datetime import datetime, timezone

from sqlalchemy import inspect

from database import engine, SessionLocal, DATABASE_URL
from auth import hash_password
import models


def q(text, choices, correct_index):
    return {"text": text, "choices": choices, "correct_index": correct_index}


CHAPTER_1_1_QUESTIONS = [
    q("What happens to most information crammed the night before a test?",
      ["It's remembered perfectly for years", "It's mostly forgotten within days",
       "It becomes a permanent skill", "It transfers automatically to new situations"], 1),
    q("Spaced repetition means:",
      ["Studying the same thing for 5 hours straight", "Reviewing material at increasing intervals over time",
       "Only studying once and trusting memory", "Studying with music playing"], 1),
    q("Why does spacing out study sessions help memory?",
      ["It forces your brain to retrieve the information again, strengthening it", "It gives your brain time to forget everything",
       "It takes less total time than cramming", "It avoids the need to understand the material"], 0),
    q("A student who crams the night before an exam is most likely to:",
      ["Recall the material well a month later", "Forget most of it within a week",
       "Never need to study again", "Understand the material more deeply than someone who studied over weeks"], 1),
    q("Which is a better long-term study strategy?",
      ["One long cram session", "Several short sessions spread across days or weeks",
       "No studying, just show up", "Memorizing without understanding"], 1),
]

CHAPTER_1_2_QUESTIONS = [
    q("Active recall means:",
      ["Reading your notes over and over", "Trying to remember information from memory, without looking",
       "Highlighting text in different colors", "Listening to a lesson passively"], 1),
    q("Which is an example of active recall?",
      ["Re-reading a chapter three times", "Closing the book and writing down everything you remember",
       "Copying notes word for word", "Watching a video twice"], 1),
    q("Why is re-reading often a weak study method?",
      ["It feels easy, which can be mistaken for actually knowing the material", "It takes too long to do",
       "It's illegal in most schools", "It only works for math"], 0),
    q("Flashcards you quiz yourself with are an example of:",
      ["Passive review", "Active recall", "Cramming", "Group study"], 1),
    q("After reading a chapter, the best next step for active recall is to:",
      ["Immediately re-read it again", "Close the material and try to summarize it from memory",
       "Move to the next chapter without reviewing", "Highlight the important sentences"], 1),
]

MODULE_1_EXAM_QUESTIONS = [
    q("Cramming the night before a test mostly leads to:",
      ["Long-term mastery", "Short-term memory that fades quickly",
       "Better understanding than studying over weeks", "No need to ever review again"], 1),
    q("Spaced repetition works because it:",
      ["Takes less effort than cramming", "Forces repeated retrieval over time, which strengthens memory",
       "Avoids the need to understand anything", "Only works for languages"], 1),
    q("Active recall is best described as:",
      ["Reading slowly", "Testing yourself on material without looking at notes",
       "Copying your notes neatly", "Listening to a recording"], 1),
    q("A student highlights an entire textbook chapter in yellow. This is an example of:",
      ["Active recall", "A passive technique that can feel like learning without testing memory",
       "Spaced repetition", "The 5 Whys"], 1),
    q("Which study plan best uses spaced repetition for a test in 4 weeks?",
      ["One 6-hour session the night before", "Short review sessions in week 1, 2, 3, and the week of the test",
       "No studying until the day before", "Reading the textbook once start to finish"], 1),
    q("The main risk of re-reading notes as a study method is:",
      ["It's too fast", "Familiarity with the text can be mistaken for actually remembering it",
       "It's more expensive than other methods", "It only works for science subjects"], 1),
    q("Closing your notes and writing down everything you remember about a topic is:",
      ["Passive review", "Active recall", "Cramming", "A waste of time"], 1),
    q("Why might cramming feel effective even though it isn't for long-term memory?",
      ["It produces a short-term performance boost that fades quickly", "It's scientifically proven to be the best method",
       "It builds skills that last for years", "It's identical to spaced repetition"], 0),
    q("Flashcards used to quiz yourself (rather than just reading them) are an example of:",
      ["Cramming", "Active recall", "Passive re-reading", "Group study"], 1),
    q("Which combination best supports long-term learning?",
      ["Cramming + re-reading", "Active recall + spaced repetition",
       "Highlighting + listening passively", "Memorizing without understanding"], 1),
]

CHAPTER_2_1_QUESTIONS = [
    q("Which is an example of a lazy question?",
      ["Why did the market crash in 1929 specifically?", "What's the answer?",
       "What assumption am I making here that might be wrong?", "How does this connect to what we learned last week?"], 1),
    q("A good question usually:",
      ["Can be answered with a single word", "Shows the asker already tried to think it through",
       "Avoids any specific details", "Is asked without listening to the lesson first"], 1),
    q("Which question shows the most critical thinking?",
      ["Is this right?", "What's the homework?", "What evidence would prove this idea wrong?", "Can you just tell me the answer?"], 2),
    q("Why do lazy questions slow down learning?",
      ["They take too long to ask", "They skip the thinking step, so the asker doesn't build understanding",
       "Teachers refuse to answer them", "They are too specific"], 1),
    q("Turning 'What is photosynthesis?' into a better question might look like:",
      ["What is photosynthesis? asked twice", "Why do plants need sunlight specifically, and what would happen without it?",
       "Is this on the test?", "Can someone else answer this?"], 1),
]

CHAPTER_2_2_QUESTIONS = [
    q("The 5 Whys technique is used to:",
      ["Memorize facts faster", "Find the root cause of a problem by repeatedly asking why", "Grade an exam", "Write a 5-paragraph essay"], 1),
    q("In the 5 Whys, each 'why' should:",
      ["Repeat the same question exactly", "Dig one level deeper into the cause behind the previous answer",
       "Change the topic entirely", "Be answered with 'I don't know'"], 1),
    q("Why is it called '5' Whys specifically?",
      ["It must always be exactly 5 questions, no more or less", "5 is a rough guide; the real goal is reaching a root cause, however many whys that takes",
       "It only works with 5 people", "It only works 5% of the time"], 1),
    q("The first answer in a 5 Whys chain is usually:",
      ["The root cause", "A surface-level symptom, not the real cause", "Irrelevant", "The only answer that matters"], 1),
    q("The 5 Whys technique is most useful for:",
      ["Formatting a document", "Understanding why a problem really happened, not just its symptoms",
       "Memorizing vocabulary", "Choosing a font"], 1),
]

MODULE_2_EXAM_QUESTIONS = [
    q("A lazy question is one that:",
      ["Shows deep thought", "Can be answered without any real thinking, like 'what's the answer?'",
       "Uses the 5 Whys", "Is always too long"], 1),
    q("The 5 Whys technique helps you find:",
      ["The fastest answer", "The root cause behind a surface problem", "Your test score", "A study schedule automatically"], 1),
    q("'Why does this work better than that in this specific case?' is an example of:",
      ["A lazy question", "A good, specific question", "An unanswerable question", "A yes/no question"], 1),
    q("In a 5 Whys chain, the answer to the first 'why' is usually:",
      ["The deepest root cause", "A surface symptom that needs more digging", "Irrelevant to the problem", "The final answer"], 1),
    q("Which shows critical thinking?",
      ["What's the homework?", "What assumption here might be wrong?", "Can you just tell me?", "Is this on the test?"], 1),
    q("The number '5' in the 5 Whys technique is:",
      ["A strict rule that can never change", "A rough guide — you stop once you reach a real root cause",
       "The number of people required", "Irrelevant to the method"], 1),
    q("A good question generally requires the asker to:",
      ["Avoid thinking entirely", "Think about the topic first", "Ask the same question repeatedly without changes",
       "Wait for someone else to ask first"], 1),
    q("For 'I failed the test,' which is most likely the ACTUAL root cause after digging with 5 Whys?",
      ["I'm just bad at tests", "I never built a study schedule", "The test was too hard", "I don't like the subject"], 1),
    q("Lazy questions slow down learning mainly because they:",
      ["Take too long to type", "Skip the thinking step that builds real understanding", "Annoy teachers", "Are too specific"], 1),
    q("Which technique is designed to move past a surface-level symptom?",
      ["Cramming", "The 5 Whys", "Re-reading", "Highlighting"], 1),
]

CHAPTER_3_1_QUESTIONS = [
    q("A learning gap is:",
      ["A break between school terms", "The difference between what you currently know and what you need to know",
       "A grade on a report card", "A type of exam"], 1),
    q("The best way to find a real learning gap is to:",
      ["Assume you know everything", "Test yourself honestly and notice where you hesitate or get stuck",
       "Only ask your friends", "Avoid thinking about it"], 1),
    q("'Could I teach this to someone else right now?' is a good test because:",
      ["Teaching is always required", "If you can't explain it simply, you likely don't understand it fully yet",
       "It has nothing to do with understanding", "It only works for math"], 1),
    q("Which is a sign of a learning gap?",
      ["Feeling confident and bored with a topic", "Hesitating or guessing when asked to explain a topic",
       "Finishing homework quickly", "Already having a certificate"], 1),
    q("Finding learning gaps matters because:",
      ["It helps you know exactly what to focus on next", "It has no real use",
       "It replaces the need to study", "It only matters for teachers"], 0),
]

CHAPTER_3_2_QUESTIONS = [
    q("Which is a well-formed learning goal?",
      ["Get better at English", "Read one English short story and summarize it every day for 2 weeks",
       "Study more", "Pass the class"], 1),
    q("A specific, time-bound goal is better than a vague one because:",
      ["It's easier to tell if you actually did it", "Vague goals are illegal in school",
       "Specific goals take less effort", "Time-bound goals never fail"], 0),
    q("'Get better at math' is a weak goal mainly because:",
      ["Math is hard", "It doesn't say what exactly to do or by when, so you can't tell if you achieved it",
       "It's too specific", "It's too short"], 1),
    q("A realistic learning goal should match:",
      ["What a top student can do, regardless of your situation", "The time and resources you actually have available",
       "What sounds impressive to others", "Nothing — ambition matters more than realism"], 1),
    q("Which is the most trackable goal?",
      ["Improve my writing", "Write one paragraph a day for 2 weeks and reread it after",
       "Be a better student", "Try harder"], 1),
]

MODULE_3_EXAM_QUESTIONS = [
    q("A learning gap is best described as:",
      ["A school holiday", "The gap between current knowledge and what's needed", "A disciplinary record", "A type of certificate"], 1),
    q("The best way to find a learning gap is to:",
      ["Assume everything is fine", "Test yourself honestly and notice where you struggle",
       "Skip the topic entirely", "Wait for a teacher to tell you"], 1),
    q("Being unable to explain a topic simply to someone else usually means:",
      ["You fully understand it", "You likely have a gap in understanding it", "The topic is too easy", "Nothing in particular"], 1),
    q("A good learning goal should be:",
      ["Vague and open-ended", "Specific, time-bound, and realistic",
       "As ambitious as possible with no timeline", "Decided by someone else"], 1),
    q("'Get better at math' fails as a goal mainly because it's:",
      ["Too specific", "Not specific or time-bound, so progress can't be measured", "Too short", "Too realistic"], 1),
    q("A realistic goal takes into account:",
      ["Only what sounds impressive", "The time and resources you actually have",
       "What everyone else is doing", "Nothing but ambition"], 1),
    q("Which goal is most trackable week to week?",
      ["Study more", "Practice 10 algebra problems a day for 2 weeks", "Try harder", "Get smarter"], 1),
    q("Finding your learning gaps before setting a goal helps because:",
      ["It tells you exactly what the goal should focus on", "It has no connection to goal-setting",
       "It replaces the need for a goal", "It only applies to math"], 0),
    q("A personal learning plan typically includes:",
      ["A gap, a specific goal, and a way to check progress", "Only a deadline", "Only a subject name", "A list of other people's goals"], 0),
    q("The main purpose of building a personal learning plan is to:",
      ["Impress a teacher", "Turn a vague intention to 'do better' into something specific you can actually act on and track",
       "Avoid studying", "Replace all exams"], 1),
]

CHAPTER_4_1_QUESTIONS = [
    q("Previewing a chapter before reading it closely means:",
      ["Reading the whole thing twice", "Skimming headings and turning them into questions you want the reading to answer",
       "Memorizing the table of contents", "Skipping the chapter entirely"], 1),
    q("Reading with a purpose mainly helps because it:",
      ["Makes reading faster no matter what", "Gives your brain something specific to look for, instead of passively absorbing words",
       "Removes the need to take notes", "Only works for fiction"], 1),
    q("A student who reads a chapter start to finish with no questions in mind is mostly:",
      ["Reading actively", "Reading passively, with little to focus the brain's attention", "Guaranteed to remember it", "Using the 5 Whys"], 1),
    q("Turning a heading like 'The Causes of World War I' into a question before reading would look like:",
      ["Skipping the section", "What actually caused World War I, and which cause mattered most?", "World War I happened in 1914", "Copying the heading twice"], 1),
    q("The main point of reading with a purpose is to:",
      ["Finish faster regardless of understanding", "Give your reading a specific goal instead of just moving your eyes over text", "Avoid taking notes", "Make the book shorter"], 1),
]

CHAPTER_4_2_QUESTIONS = [
    q("Notes written by copying sentences word-for-word from the text are:",
      ["The most useful kind of notes", "Weak notes -- copying doesn't force you to understand or process the material", "Required for every subject", "The fastest way to learn"], 1),
    q("Writing notes in your own words is more useful mainly because:",
      ["It looks neater", "It forces you to process and understand the idea, not just transcribe it", "It takes less time than copying", "Teachers prefer handwriting"], 1),
    q("A short summary at the end of a set of notes is useful because it:",
      ["Repeats the notes exactly", "Forces you to condense the material into what actually mattered", "Is required by law", "Replaces the need to ever read the notes again"], 1),
    q("Organizing notes around the questions you asked before reading helps because:",
      ["It makes the notes longer", "It keeps the notes connected to what you were actually trying to find out", "Questions are required by every teacher", "It avoids the need for a summary"], 1),
    q("Reviewing and rewriting your notes shortly after taking them helps mainly because:",
      ["It wastes time best spent elsewhere", "It's a form of active recall and spaced review while the material is still fresh", "Notes decay if untouched for an hour", "It replaces the original reading"], 1),
]

MODULE_4_EXAM_QUESTIONS = [
    q("Skimming headings and turning them into questions before reading closely is called:",
      ["Cramming", "Reading with a purpose", "Passive review", "The 5 Whys"], 1),
    q("Reading a chapter start to finish with nothing specific in mind to look for is:",
      ["The most effective method", "Passive reading, with little for the brain to focus on", "Required before note-taking", "A form of active recall"], 1),
    q("Copying sentences directly from a textbook into your notes:",
      ["Is the strongest note-taking method", "Skips the processing that actually builds understanding", "Is required for every class", "Guarantees good recall later"], 1),
    q("Writing notes in your own words works better than copying because it:",
      ["Is always faster", "Forces you to actually process the idea rather than transcribe it", "Avoids needing to read the material first", "Is required by most schools"], 1),
    q("A good use of a short summary at the end of your notes is to:",
      ["Repeat the notes word for word", "Condense everything down to what actually mattered", "Replace the lesson entirely", "Make the notes look longer"], 1),
    q("Turning 'The Causes of World War I' into 'What actually caused it, and which cause mattered most?' is an example of:",
      ["A lazy question", "Reading with a purpose", "Passive note-taking", "Cramming"], 1),
    q("Reviewing your notes shortly after taking them is useful mainly because it:",
      ["Is a form of active recall while the material is still fresh", "Replaces the need to ever study again", "Only matters for math", "Makes the notes permanent automatically"], 0),
    q("The biggest weakness of copying text word-for-word as 'notes' is that it:",
      ["Takes too long to type", "Can feel like studying without requiring any real understanding", "Is illegal in most schools", "Only works for short chapters"], 1),
    q("Organizing notes around questions you asked before reading helps you:",
      ["Avoid reading the material at all", "Stay focused on what you were actually trying to find out, not just copy everything", "Finish faster regardless of understanding", "Skip the summary step"], 1),
    q("Which combination best describes effective reading and note-taking?",
      ["Read passively, copy notes word-for-word", "Preview with questions, read actively, take notes in your own words, then summarize",
       "Skip the preview, read once, never review notes", "Memorize the headings only"], 1),
]

CHAPTER_5_1_QUESTIONS = [
    q("The forgetting curve describes:",
      ["How memory improves the longer you wait to review", "How quickly new information fades if it's never reviewed again",
       "A fixed schedule every student must follow exactly", "Why cramming is the best method"], 1),
    q("Information fades fastest:",
      ["A year after you learn it", "Soon after you first learn it, unless it's reviewed", "Only if you never liked the subject", "Only during exams"], 1),
    q("Reviewing material at the right time mainly does what to the forgetting curve?",
      ["Nothing -- the curve is fixed", "Resets it, so the information fades more slowly after each review", "Makes you forget faster", "Only works once per topic ever"], 1),
    q("Why does reviewing material shortly before you'd naturally forget it work so well?",
      ["It's a coincidence", "It strengthens the memory right as it's about to fade, which is also spaced repetition in action", "It takes more time than any other method", "It only works for languages"], 1),
    q("A student who learns something once and never reviews it again will most likely:",
      ["Remember it perfectly forever", "Forget most of it along the forgetting curve", "Understand it more deeply with time", "Need to learn it only partially"], 1),
]

CHAPTER_5_2_QUESTIONS = [
    q("Chunking means:",
      ["Memorizing one giant block of information at once", "Breaking a long list into smaller, grouped pieces that are easier to hold in memory",
       "Writing information down once and never looking at it again", "A type of exam"], 1),
    q("A phone number split into groups like 555-123-4567, instead of one long string of digits, is an example of:",
      ["Cramming", "Chunking", "A lazy question", "The forgetting curve"], 1),
    q("A mnemonic is:",
      ["A type of final exam", "A memory trick, like an acronym or a story, that makes information easier to recall", "A rule that only works for math", "A way to avoid studying"], 1),
    q("Connecting new information to something you already know and understand (elaboration) helps memory mainly because:",
      ["It makes the new information longer", "It gives the new fact an existing 'hook' in memory to attach to, instead of floating alone", "It replaces the need for review", "It only works for numbers"], 1),
    q("Which is the best example of using a memory trick rather than brute-force memorizing?",
      ["Reading a list 50 times in a row", "Turning the first letters of a list into a memorable acronym", "Ignoring the list entirely", "Writing the list once and hoping"], 1),
]

MODULE_5_EXAM_QUESTIONS = [
    q("The forgetting curve shows that new information:",
      ["Gets stronger automatically over time with no effort", "Fades fastest soon after learning it, unless it's reviewed", "Never fades once read once", "Only fades for difficult subjects"], 1),
    q("Reviewing material at the right time does what to the forgetting curve?",
      ["Has no effect", "Resets it, slowing the rate of fading", "Speeds up forgetting", "Only matters right before an exam"], 1),
    q("Chunking is best described as:",
      ["Studying for long, unbroken hours", "Breaking a long list into smaller, grouped pieces", "A type of final exam", "Reading the same page repeatedly"], 1),
    q("A phone number written as 555-123-4567 instead of 5551234567 demonstrates:",
      ["Cramming", "Chunking", "The 5 Whys", "A lazy question"], 1),
    q("A mnemonic such as an acronym or short story works by:",
      ["Replacing the need to understand the material", "Making information easier to recall through a memorable trick", "Only working for numbers", "Being required by every teacher"], 1),
    q("Connecting a new fact to something you already understand well is called:",
      ["Cramming", "Elaboration", "The forgetting curve", "A lazy question"], 1),
    q("Why does elaboration (linking new info to existing knowledge) help memory?",
      ["It gives the new fact an existing hook in memory to attach to", "It makes the new fact longer to read", "It avoids the need for review entirely", "It only works in science class"], 0),
    q("A student memorizing a long vocabulary list would most benefit from:",
      ["Reading the whole list once and moving on", "Chunking it into smaller groups and reviewing those groups over several days", "Cramming it the night before the test only", "Ignoring the hardest words"], 1),
    q("Which pairing best fights the forgetting curve over time?",
      ["Chunking + cramming once", "Spaced review + mnemonics/elaboration", "Re-reading once + ignoring review", "Highlighting + no review"], 1),
    q("The main reason memory tricks like mnemonics and chunking work is that they:",
      ["Make information shorter to read", "Make information easier for the brain to organize, store, and later retrieve", "Replace the need to understand the material", "Only apply to exams, not real life"], 1),
]

CHAPTER_6_1_QUESTIONS = [
    q("A fact is best described as:",
      ["Something many people believe", "A claim that can be checked and verified against evidence", "Whatever sounds the most convincing", "The same thing as an opinion"], 1),
    q("An opinion differs from a fact in that an opinion is:",
      ["Always false", "A judgment or preference that can't simply be verified true or false", "Always true", "Something no one is allowed to disagree with"], 1),
    q("'This city has 3 million people' and 'this is the best city to live in' differ because:",
      ["Both are facts", "The first can be checked with data; the second is a judgment of value", "Both are opinions", "Neither can ever be checked"], 1),
    q("'Everyone says this product is amazing' is weak support for a claim mainly because:",
      ["It's always false", "Popularity isn't evidence that the claim is actually true", "It's always true", "It's a verifiable fact"], 1),
    q("Treating an unproven claim as true just because it's repeated often is risky because:",
      ["Repetition is the same as proof", "Repetition alone doesn't make something factually correct", "Repeated claims are always false", "Only experts are allowed to repeat claims"], 1),
]

CHAPTER_6_2_QUESTIONS = [
    q("Before accepting a claim, a critical thinker should first ask:",
      ["Who said it last?", "What evidence actually supports this?", "Is it popular on social media?", "Is it short and catchy?"], 1),
    q("Considering who is making a claim and what they might gain from it is useful because it:",
      ["Always proves the claim false", "Helps you notice a possible bias affecting how the claim is presented", "Is irrelevant to whether something is true", "Only matters in court"], 1),
    q("One example that fits a claim is usually:",
      ["Enough to prove a general rule", "Not enough on its own to prove a broad, general claim", "Always stronger than a pattern of evidence", "Proof that the opposite is false"], 1),
    q("A source with an obvious financial interest in a claim being believed should be treated with:",
      ["Automatic full trust", "Extra scrutiny of their evidence, not automatic rejection or automatic trust", "Complete dismissal with no evaluation", "No more attention than any other source"], 1),
    q("Strong evidence for a claim typically looks like:",
      ["A single anecdote", "Multiple, checkable examples or data pointing the same direction", "A confident tone of voice", "How many people shared it online"], 1),
]

MODULE_6_EXAM_QUESTIONS = [
    q("A fact is a claim that:",
      ["Everyone agrees with", "Can be checked and verified against evidence", "Is always popular", "Cannot be questioned"], 1),
    q("An opinion is best described as:",
      ["A verified fact", "A judgment or preference that isn't simply true or false", "Always incorrect", "Something no one may disagree with"], 1),
    q("'This is the best movie ever made' is an example of:",
      ["A verifiable fact", "An opinion", "A statistic", "A law of physics"], 1),
    q("'Everyone online says this is true' is weak evidence mainly because:",
      ["Popularity equals proof", "Popularity alone doesn't make a claim factually correct", "It's always a lie", "Online claims are always facts"], 1),
    q("Before accepting a claim, the first thing a critical thinker should ask is:",
      ["Who shared it first?", "What evidence actually supports it?", "How many likes does it have?", "Is it short enough to remember?"], 1),
    q("Considering who makes a claim and what they might gain from it helps you:",
      ["Automatically disprove the claim", "Notice a possible bias shaping how the claim is presented", "Ignore the claim entirely", "Prove the claim true"], 1),
    q("A single example supporting a broad claim is usually:",
      ["Enough proof on its own", "Not sufficient on its own to prove a general rule", "Stronger than a pattern of data", "Proof of the opposite claim"], 1),
    q("A source with a financial interest in a claim should be treated with:",
      ["Full automatic trust", "Extra scrutiny of their evidence specifically", "Complete automatic dismissal", "The same weight as any source, no more thought needed"], 1),
    q("Strong evidence for a claim generally involves:",
      ["One confident anecdote", "Multiple checkable examples or data pointing the same direction", "A loud, confident tone", "A large number of shares or likes"], 1),
    q("The overall skill this module builds is:",
      ["Accepting any claim stated confidently", "Separating verifiable facts from opinions and checking the evidence behind claims", "Memorizing more vocabulary", "Avoiding all claims entirely"], 1),
]

CHAPTER_7_1_QUESTIONS = [
    q("Confirmation bias is the tendency to:",
      ["Seek out information that challenges your existing beliefs", "Seek out and favor information that confirms what you already believe", "Always be correct", "Never form an opinion"], 1),
    q("A student who only reads articles that agree with their existing opinion is likely experiencing:",
      ["The forgetting curve", "Confirmation bias", "Active recall", "A false cause"], 1),
    q("Jumping to a broad conclusion from a very small sample (like one or two examples) is risky because:",
      ["Small samples always represent everyone perfectly", "A small sample may not reflect the larger pattern at all", "It's the fastest way to the correct answer", "It's required for good reasoning"], 1),
    q("'I met two rude people from that city, so everyone there must be rude' is an example of:",
      ["Strong, careful reasoning", "Jumping to a conclusion from too small a sample", "A verified fact", "Elaboration"], 1),
    q("Being aware of confirmation bias helps mainly by:",
      ["Making you agree with everyone", "Reminding you to also look for information that challenges your current belief", "Proving your belief is correct", "Removing the need to check evidence"], 1),
]

CHAPTER_7_2_QUESTIONS = [
    q("A strawman argument happens when someone:",
      ["Accurately restates an opponent's point before responding", "Misrepresents an opponent's argument to make it easier to attack", "Provides strong evidence for their claim", "Asks a clarifying question"], 1),
    q("Responding to 'we should improve public transportation' with 'so you want to ban all cars?!' is an example of:",
      ["A fair summary", "A strawman -- twisting the original point into something easier to knock down", "Strong evidence", "The 5 Whys"], 1),
    q("False cause reasoning assumes that:",
      ["Correlation always proves causation", "Because B happened after A, A must have caused B, without enough evidence", "Two unrelated events can never happen close together", "Every effect has no cause"], 1),
    q("'Sales went up the week I wore my lucky socks, so the socks caused the sales increase' is an example of:",
      ["Strong evidence", "False cause", "A strawman", "A verified fact"], 1),
    q("The best way to avoid false-cause reasoning is to:",
      ["Assume the first explanation you think of is correct", "Ask whether other explanations could also explain what happened", "Ignore timing entirely", "Only consider explanations that confirm your belief"], 1),
]

MODULE_7_EXAM_QUESTIONS = [
    q("Confirmation bias is the tendency to:",
      ["Seek out evidence that challenges your beliefs", "Favor information that confirms what you already believe", "Never hold an opinion", "Always be wrong"], 1),
    q("A student who reads only sources that agree with them is most likely showing:",
      ["Confirmation bias", "A false cause", "A strawman", "Active recall"], 0),
    q("Drawing a broad conclusion from just one or two examples is risky because:",
      ["Small samples always represent the whole group", "A small sample may not reflect the larger pattern", "It's the most reliable form of evidence", "It's required for valid reasoning"], 1),
    q("A strawman argument involves:",
      ["Fairly restating the other side's point", "Misrepresenting an argument to make it easier to attack", "Providing strong supporting evidence", "Asking a clarifying question"], 1),
    q("'So you want to ban all cars?!' in response to 'improve public transit' is an example of:",
      ["A fair summary", "A strawman", "Strong evidence", "Chunking"], 1),
    q("False cause reasoning assumes that:",
      ["Two things happening close in time proves one caused the other", "Correlation requires strong additional evidence before claiming causation", "No two events are ever related", "Timing is always irrelevant"], 0),
    q("'Sales rose the week I wore lucky socks, so the socks caused it' demonstrates:",
      ["Strong evidence", "False cause", "Chunking", "A verified fact"], 1),
    q("The best defense against false-cause reasoning is to:",
      ["Accept the first explanation that comes to mind", "Ask whether other explanations could also fit what happened", "Ignore the order events happened in", "Only look for confirming explanations"], 1),
    q("Being aware of your own confirmation bias is useful mainly because it:",
      ["Proves your belief correct", "Reminds you to also seek out information that challenges your current belief", "Removes the need for evidence", "Makes you agree with everyone"], 1),
    q("This module's thinking traps (confirmation bias, strawman, false cause) are best handled by:",
      ["Trusting your first instinct completely", "Slowing down to check the reasoning and evidence behind a claim or argument", "Avoiding all arguments entirely", "Only reading sources you already agree with"], 1),
]

CHAPTER_8_1_QUESTIONS = [
    q("Before trying to solve a problem, the most important first step is to:",
      ["Jump straight to a solution", "Define the actual problem precisely", "Ask a friend to solve it for you", "Avoid thinking about it"], 1),
    q("A vague problem statement like 'things aren't working' is weak because:",
      ["It's too specific", "It doesn't say what's actually wrong, so it's hard to know what to fix", "It's too easy to solve", "It's a verified fact"], 1),
    q("Breaking a large problem into smaller parts helps mainly because:",
      ["It makes the problem sound bigger", "Each smaller part is easier to understand and solve than the whole at once", "It avoids ever solving the real problem", "It's required by every teacher"], 1),
    q("'My grades are bad' turned into 'I'm scoring under 60% specifically on timed math tests' is an example of:",
      ["A vaguer restatement", "Defining the problem more precisely", "A lazy question", "False cause reasoning"], 1),
    q("Precisely defining a problem before acting mainly prevents:",
      ["Wasting effort solving the wrong thing", "Solving the problem too quickly", "Needing any evidence at all", "Working with other people"], 0),
]

CHAPTER_8_2_QUESTIONS = [
    q("The define-plan-try-review cycle means:",
      ["Solve the problem once and never check the result", "Define the problem, plan an approach, try it, then review what worked", "Only plan, never try anything", "Skip straight to reviewing"], 1),
    q("Reviewing after trying a solution is useful because it:",
      ["Is optional and rarely matters", "Tells you what worked and what to adjust before the next attempt", "Replaces the need to define the problem", "Only applies to math problems"], 1),
    q("This cycle connects to the 5 Whys (from an earlier module) because both techniques:",
      ["Have nothing in common", "Involve digging past the surface to understand what's really going on before acting", "Are only useful for exams", "Require no thinking at all"], 1),
    q("A student whose first attempt at a plan fails should:",
      ["Give up immediately", "Review what happened, adjust the plan, and try again", "Pretend it worked", "Blame the problem instead of reviewing"], 1),
    q("The main value of a repeatable problem-solving cycle is that it:",
      ["Guarantees the first attempt always works", "Gives you a structured way to improve instead of guessing randomly", "Removes the need to ever review your work", "Only works for schoolwork"], 1),
]

MODULE_8_EXAM_QUESTIONS = [
    q("The most important first step before solving a problem is to:",
      ["Jump straight to a solution", "Define the actual problem precisely", "Avoid thinking about it", "Ask someone else to define it for you"], 1),
    q("'Things aren't working' is a weak problem statement because it:",
      ["Is too specific", "Doesn't say what's actually wrong, making it hard to know what to fix", "Is too easy to act on", "Is a verified fact"], 1),
    q("Breaking a big problem into smaller parts mainly helps because:",
      ["It makes the problem seem larger", "Each smaller part is easier to tackle than the whole at once", "It avoids solving the real issue", "It's required by law"], 1),
    q("'My grades are bad' becoming 'I score under 60% on timed math tests specifically' is an example of:",
      ["A vaguer restatement", "Defining a problem more precisely", "False cause reasoning", "A strawman"], 1),
    q("The define-plan-try-review cycle is best summarized as:",
      ["Solve once, never check the result", "Define the problem, plan an approach, try it, then review and adjust", "Only plan, never act", "Review before defining the problem"], 1),
    q("Reviewing after trying a solution tells you:",
      ["Nothing useful", "What worked and what to adjust before trying again", "That the problem is now permanently solved", "Only whether you worked quickly"], 1),
    q("This problem-solving cycle shares a key idea with the 5 Whys technique:",
      ["Both avoid any real thinking", "Both involve digging past the surface before acting on a problem", "Neither one involves a plan", "Both are types of memory tricks"], 1),
    q("If a first attempt at solving a problem fails, the best next step is to:",
      ["Give up", "Review what happened, adjust, and try again", "Pretend the attempt worked", "Blame the problem instead of reviewing the approach"], 1),
    q("Precisely defining a problem before acting mainly helps you avoid:",
      ["Solving the wrong problem entirely", "Solving the problem too fast", "Needing a plan at all", "Working with other people"], 0),
    q("The overall value of a repeatable problem-solving cycle is that it:",
      ["Guarantees success on the first try", "Replaces random guessing with a structured way to improve", "Only applies to school assignments", "Removes the need to ever define the problem"], 1),
]

CHAPTER_9_1_QUESTIONS = [
    q("What people call 'multitasking' is usually, in reality:",
      ["Doing two things with full attention at once", "Rapid task-switching, which is slower and more error-prone than focusing on one thing", "Always more efficient than single-tasking", "A memory trick"], 1),
    q("Switching rapidly between tasks tends to make each task:",
      ["Faster and more accurate", "Slower and more error-prone than doing it with full focus", "Completely unaffected", "Only affect the first task, not the second"], 1),
    q("Phone notifications are designed, in part, to:",
      ["Minimize how often you check your phone", "Grab your attention as effectively as possible", "Help you focus better on deep work", "Have no effect on attention"], 1),
    q("A student who checks their phone every few minutes while studying is most likely:",
      ["Multitasking effectively with no cost", "Repeatedly breaking and rebuilding focus, which slows real learning", "Using active recall", "Using spaced repetition correctly"], 1),
    q("The main reason sustained focus feels hard today is that:",
      ["Human brains have changed recently", "Much of the modern environment (notifications, apps) is built to interrupt attention", "Focus has never been possible for anyone", "It's purely a matter of willpower with no environmental factor"], 1),
]

CHAPTER_9_2_QUESTIONS = [
    q("The Pomodoro technique is best described as:",
      ["One long, uninterrupted study session with no breaks", "Short focused work sprints (e.g. 25 minutes) followed by a short break", "A memory trick for lists", "A type of final exam"], 1),
    q("Designing your environment to remove distractions (like leaving your phone in another room) works by:",
      ["Relying entirely on willpower in the moment", "Removing the temptation before it can compete for your attention", "Making studying take longer", "Having no real effect on focus"], 1),
    q("Relying only on willpower to resist checking your phone, without changing your environment, tends to:",
      ["Always succeed easily", "Work less reliably than simply removing the distraction beforehand", "Be the single best strategy for focus", "Require no planning at all"], 1),
    q("A short break between Pomodoro sprints is useful because it:",
      ["Wastes time that should be spent working", "Lets attention reset before the next focused sprint", "Is required to count the session as valid", "Replaces the need to ever take a longer break"], 1),
    q("The core idea behind building a 'focus habit' is to:",
      ["Try harder to resist distraction every single time", "Set up a repeatable structure (time blocks, environment) that makes focusing easier by default", "Multitask more efficiently", "Avoid working on hard tasks entirely"], 1),
]

MODULE_9_EXAM_QUESTIONS = [
    q("What's commonly called 'multitasking' is usually:",
      ["Full attention on two things simultaneously", "Rapid task-switching, which is slower and more error-prone", "More efficient than single-tasking", "A form of spaced repetition"], 1),
    q("Rapid switching between tasks tends to make each task:",
      ["Faster and more accurate", "Slower and more error-prone", "Entirely unaffected", "Only ever improve"], 1),
    q("Phone notifications are designed, in part, to:",
      ["Reduce how often you check your phone", "Grab your attention as effectively as possible", "Help sustain deep focus", "Have no measurable effect on attention"], 1),
    q("A student checking their phone every few minutes while studying is mostly:",
      ["Multitasking with no real cost", "Repeatedly breaking and rebuilding focus, slowing real learning", "Practicing active recall", "Using the forgetting curve correctly"], 1),
    q("The Pomodoro technique involves:",
      ["One long uninterrupted session with no breaks", "Short focused sprints followed by short breaks", "A memory trick using acronyms", "A type of certificate"], 1),
    q("Leaving your phone in another room while studying is an example of:",
      ["Relying purely on willpower", "Designing your environment to remove a distraction before it competes for attention", "A memory trick", "A false-cause argument"], 1),
    q("Compared to relying only on willpower in the moment, removing a distraction beforehand tends to:",
      ["Work less reliably", "Work more reliably, since the temptation isn't there to resist", "Have exactly the same effect", "Only matter for short tasks"], 1),
    q("A short break between focused work sprints mainly helps by:",
      ["Wasting productive time", "Letting attention reset before the next sprint", "Ending the study session for the day", "Replacing the need for any focused work at all"], 1),
    q("The core idea of building a 'focus habit' is to:",
      ["Use raw willpower harder each time", "Set up a repeatable structure that makes focusing the easy default", "Multitask as much as possible", "Avoid difficult tasks"], 1),
    q("The main reason sustained focus feels hard in a modern environment is that:",
      ["Attention spans are permanently broken", "Much of that environment is actively built to interrupt and capture attention", "Focus has never been achievable", "It depends only on personality, not environment"], 1),
]

CHAPTER_10_1_QUESTIONS = [
    q("Receiving feedback well mainly requires:",
      ["Treating all feedback as a personal attack", "Separating feedback about your work from feedback about your worth as a person", "Rejecting any criticism immediately", "Agreeing with every piece of feedback automatically"], 1),
    q("A student who hears 'this paragraph is confusing' and thinks 'I'm a bad writer forever' is:",
      ["Correctly separating the work from their self-worth", "Collapsing feedback about the work into a judgment about themselves", "Using feedback effectively", "Demonstrating a growth mindset"], 1),
    q("Treating feedback as information rather than an attack helps because it:",
      ["Removes any usefulness from the feedback", "Makes it easier to actually use the feedback to improve", "Means you should ignore all feedback", "Only applies to feedback you already agree with"], 1),
    q("Defensive reactions to feedback (excuses, immediate pushback) tend to:",
      ["Help you absorb the feedback fully", "Make it harder to actually hear and use what's useful in the feedback", "Have no effect either way", "Only happen when the feedback is wrong"], 1),
    q("The healthiest way to respond to critical feedback on a piece of work is to:",
      ["Assume the person is attacking you personally", "Consider it as specific information about the work, separate from your value as a person", "Ignore it completely", "Argue immediately without listening"], 1),
]

CHAPTER_10_2_QUESTIONS = [
    q("Specific feedback like 'the intro doesn't explain why this matters' is more useful than vague feedback like 'this is bad' because it:",
      ["Is more insulting", "Tells the person exactly what to look at and improve", "Takes longer to say", "Avoids giving any direction at all"], 1),
    q("Giving feedback that is both honest and respectful means:",
      ["Avoiding honesty to spare feelings", "Being truthful about the work while being considerate of the person receiving it", "Being harsh to prove you're being honest", "Saying only positive things regardless of quality"], 1),
    q("Vague praise like 'good job' is less useful as feedback mainly because it:",
      ["Is always false", "Doesn't tell the person what specifically worked, so they can't repeat it intentionally", "Is too long", "Only applies to written work"], 1),
    q("Feedback that focuses on the work itself, not the person's character, is more useful because it:",
      ["Avoids giving any real information", "Keeps the feedback actionable instead of feeling like a personal judgment", "Means the feedback can't be specific", "Is always softer and less honest"], 1),
    q("A well-given piece of feedback generally includes:",
      ["A vague overall impression only", "A specific observation and what could be done differently", "Only criticism, with nothing that worked", "No actual detail, just a rating"], 1),
]

MODULE_10_EXAM_QUESTIONS = [
    q("Receiving feedback well mainly requires:",
      ["Treating all feedback as a personal attack", "Separating feedback about your work from feedback about your self-worth", "Dismissing any criticism automatically", "Agreeing with every comment without thinking"], 1),
    q("A student who hears 'this paragraph is confusing' and concludes 'I'm a bad writer forever' is:",
      ["Correctly separating work from self-worth", "Collapsing feedback on the work into a judgment about themselves", "Demonstrating a growth mindset", "Using feedback effectively"], 1),
    q("Treating feedback as information rather than an attack makes it:",
      ["Less useful", "Easier to actually act on and improve from", "Something to ignore entirely", "Only valid if you already agree with it"], 1),
    q("A defensive reaction to feedback (excuses, instant pushback) tends to:",
      ["Help you absorb it fully", "Make it harder to hear and use what's actually useful in it", "Have no real effect", "Only occur when feedback is incorrect"], 1),
    q("Specific feedback like 'the intro doesn't explain why this matters' beats vague feedback like 'this is bad' because it:",
      ["Is harsher", "Tells the person exactly what to look at and improve", "Avoids giving direction", "Takes less effort to say"], 1),
    q("Giving feedback that is both honest and respectful means:",
      ["Avoiding all criticism to spare feelings", "Being truthful about the work while considerate of the person", "Being harsh to prove honesty", "Only giving praise"], 1),
    q("Vague praise like 'good job' with no detail is weak feedback mainly because it:",
      ["Is always untrue", "Doesn't tell the person what specifically worked, so they can't repeat it on purpose", "Takes too long to say", "Only applies to group work"], 1),
    q("Focusing feedback on the work rather than the person's character keeps it:",
      ["Vague and unhelpful", "Actionable rather than feeling like a personal judgment", "Impossible to be specific about", "Always softer than it should be"], 1),
    q("A well-given piece of feedback usually includes:",
      ["Only an overall rating", "A specific observation and a concrete suggestion for what to do differently", "Only criticism, nothing that worked", "No detail at all"], 1),
    q("The overall goal of this module is to help students:",
      ["Avoid feedback entirely", "Use feedback -- given and received -- as a tool for improvement rather than a verdict on self-worth", "Only give feedback they're asked for", "Treat all feedback as equally valid regardless of specificity"], 1),
]

CHAPTER_11_1_QUESTIONS = [
    q("A growth mindset is the belief that:",
      ["Ability is fixed at birth and cannot change", "Ability can grow through effort, strategy, and practice", "Talent is the only thing that matters", "Mistakes should always be avoided, never learned from"], 1),
    q("A fixed mindset tends to treat failure as:",
      ["Useful information to learn from", "Proof that you simply aren't capable, full stop", "Irrelevant to ability", "A sign to try a different strategy"], 1),
    q("A student with a growth mindset who fails a test is more likely to think:",
      ["'I'm just bad at this subject, there's no point trying'", "'What specifically can I do differently next time?'", "'This proves I'll never improve'", "'Grades don't matter at all'"], 1),
    q("Believing ability can grow with effort and strategy mainly changes:",
      ["Nothing about how you respond to failure", "How you respond to setbacks -- as something to learn from rather than a permanent verdict", "Only how fast you read", "Whether you ever need to practice"], 1),
    q("Mindset (growth vs. fixed) mainly affects:",
      ["How talented you were born", "How you interpret and respond to failure and difficulty", "Your grades directly, with no other factor involved", "Nothing measurable"], 1),
]

CHAPTER_11_2_QUESTIONS = [
    q("A personal retrospective after a mistake should identify:",
      ["Only that something went wrong, with no further detail", "Specifically what happened, why it happened, and one concrete change for next time", "Whose fault it was, and nothing else", "Nothing -- it's better to move on immediately"], 1),
    q("'I'll just try harder next time' is a weak retrospective conclusion because it:",
      ["Is too specific", "Doesn't identify any specific, actionable change to actually make", "Guarantees improvement", "Uses the 5 Whys correctly"], 1),
    q("Using a technique like the 5 Whys during a retrospective helps by:",
      ["Stopping at the first surface-level reason", "Digging past the surface reason to find what actually caused the mistake", "Avoiding the need to identify a cause at all", "Making the problem feel bigger than it is"], 1),
    q("The main point of running a retrospective on a mistake is to:",
      ["Assign blame and stop there", "Turn a vague bad feeling into one specific, useful lesson for next time", "Prove the mistake didn't matter", "Avoid thinking about it again"], 1),
    q("A good retrospective ends with:",
      ["No real conclusion", "One concrete, specific change to try next time", "A list of excuses", "A decision to never attempt the task again"], 1),
]

MODULE_11_EXAM_QUESTIONS = [
    q("A growth mindset is the belief that:",
      ["Ability is fixed and cannot change", "Ability can grow through effort, strategy, and practice", "Only natural talent matters", "Mistakes should always be avoided entirely"], 1),
    q("A fixed mindset tends to treat failure as:",
      ["Useful information to act on", "Proof that you simply aren't capable", "A sign to try a new strategy", "Irrelevant to future performance"], 1),
    q("A student with a growth mindset who fails a test is more likely to think:",
      ["'I'll never be good at this'", "'What specifically can I change next time?'", "'Grades don't matter at all'", "'This proves I have no ability'"], 1),
    q("Mindset (growth vs. fixed) mainly shapes:",
      ["How much natural talent you were born with", "How you interpret and respond to failure and difficulty", "Nothing measurable about behavior", "Only your reading speed"], 1),
    q("A personal retrospective after a mistake should identify:",
      ["Only that something went wrong", "What happened, why it happened, and one concrete change for next time", "Whose fault it was and nothing more", "Nothing -- better to move on immediately"], 1),
    q("'I'll just try harder next time' is a weak retrospective conclusion mainly because it:",
      ["Is too specific to act on", "Isn't a specific, actionable change at all", "Is guaranteed to work", "Uses the 5 Whys correctly"], 1),
    q("Using the 5 Whys during a retrospective helps by:",
      ["Stopping at the first surface explanation", "Digging past the surface reason to find the actual cause", "Avoiding identifying any cause", "Making the mistake feel permanent"], 1),
    q("The main point of a retrospective on a mistake is to:",
      ["Assign blame and stop", "Turn a vague bad feeling into one specific, useful lesson", "Prove the mistake didn't matter", "Avoid ever thinking about it again"], 1),
    q("A good retrospective should end with:",
      ["No real conclusion", "One concrete, specific change to try next time", "A list of excuses", "A decision to quit the subject"], 1),
    q("The overall link between mindset and retrospectives in this module is that:",
      ["They're unrelated ideas", "A growth mindset makes it easier to run an honest retrospective instead of just feeling bad about a mistake", "Retrospectives only work with a fixed mindset", "Mindset has nothing to do with how you respond to failure"], 1),
]

CHAPTER_12_1_QUESTIONS = [
    q("This course's techniques (spaced repetition, active recall, good questions, evidence-checking, focus habits, and more) work best when treated as:",
      ["Separate, unrelated tricks to use one at a time", "One connected system that reinforces itself across how you learn", "Optional extras that don't need to work together", "Techniques to memorize but never actually use"], 1),
    q("Reviewing the course's big ideas as a connected system, rather than isolated tricks, mainly helps because:",
      ["Each idea works identically alone and together", "Many of them reinforce each other -- for example, active recall and spaced review work together, and the 5 Whys supports both problem-solving and retrospectives", "It makes the course harder for no benefit", "Systems thinking has nothing to do with learning"], 1),
    q("Which pair of ideas from this course most directly reinforce each other?",
      ["Chunking and false-cause reasoning", "Active recall and spaced repetition -- both rely on retrieving memory over time", "Strawman arguments and mnemonics", "Pomodoro sprints and the forgetting curve have no relationship"], 1),
    q("The 5 Whys technique, introduced for asking better questions, also turned out to support:",
      ["Only vocabulary memorization", "Both deeper problem-solving and honest retrospectives on mistakes", "Nothing outside the original module", "Only final exams"], 1),
    q("Treating this course's ideas as one system rather than a checklist mainly means:",
      ["Using exactly one technique and ignoring the rest", "Recognizing how the techniques combine and support each other in real studying and thinking", "Memorizing the module titles only", "Finishing the course without applying anything"], 1),
]

CHAPTER_12_2_QUESTIONS = [
    q("Revisiting your personal learning plan from earlier in the course is useful because:",
      ["A learning plan should never change once written", "You now know more techniques (memory tricks, focus habits, feedback use) that can make the plan sharper", "Plans are only useful once and should then be discarded", "Updating a plan means the first version was worthless"], 1),
    q("A learner who writes a learning plan once and never revisits it is:",
      ["Following the best practice taught in this course", "Missing the chance to improve the plan with everything learned since", "Guaranteed to succeed regardless", "Using active recall correctly"], 1),
    q("'Becoming your own teacher' in this context mainly means:",
      ["Never needing anyone else's feedback again", "Taking deliberate, ongoing control of how you learn, instead of learning by accident", "Teaching a formal class", "Memorizing every fact you encounter"], 1),
    q("A capstone reflection on 3-4 techniques you'll actually keep using is valuable because it:",
      ["Forces you to use every technique from the course at once", "Turns a long list of ideas into a short, realistic system you'll actually follow", "Replaces the need to ever check your own progress", "Is purely a formality with no real use"], 1),
    q("Checking in a month later on whether your personal learning system is working is an example of:",
      ["Cramming", "Applying a review/retrospective habit to your own learning system, not just to individual mistakes", "A lazy question", "The forgetting curve failing"], 1),
]

MODULE_12_EXAM_QUESTIONS = [
    q("This course's techniques work best when treated as:",
      ["Separate tricks used in isolation", "One connected system that reinforces itself", "Optional extras with no real connection", "Facts to memorize but never apply"], 1),
    q("Which pair of ideas from the course most directly reinforce each other?",
      ["Chunking and strawman arguments", "Active recall and spaced repetition, since both rely on retrieving memory over time", "Pomodoro sprints and false-cause reasoning", "Mnemonics and confirmation bias"], 1),
    q("The 5 Whys technique, first introduced for asking better questions, also supports:",
      ["Only vocabulary memorization", "Deeper problem-solving and honest retrospectives on mistakes", "Nothing beyond its original module", "Only the final exam"], 1),
    q("Revisiting a personal learning plan written earlier in the course is useful because:",
      ["Plans should never be changed once written", "New techniques learned since can make the plan sharper and more realistic", "Updating it proves the first version was worthless", "Plans are disposable after one use"], 1),
    q("A learner who writes a learning plan once and never revisits it is:",
      ["Following this course's best practice", "Missing the chance to improve it with everything learned since", "Guaranteed to succeed regardless", "Demonstrating active recall"], 1),
    q("'Becoming your own teacher' mainly means:",
      ["Never needing feedback from anyone again", "Taking deliberate, ongoing control of how you learn, instead of learning by accident", "Formally teaching a class to others", "Memorizing every fact you ever encounter"], 1),
    q("Writing down 3-4 techniques you'll actually keep using, rather than all of them at once, is valuable because it:",
      ["Forces equal use of every technique from the course", "Turns a long list of ideas into a short, realistic system you'll actually follow", "Removes the need to ever check progress again", "Is a pure formality with no function"], 1),
    q("Checking in a month later on whether your personal learning system is working is itself an example of:",
      ["Cramming", "Applying a review/retrospective habit to your own learning system", "A lazy question", "The forgetting curve failing you"], 1),
    q("The overall purpose of this final module is to:",
      ["Introduce a brand new, unrelated skill", "Help students connect everything learned into one system they'll keep using and revising", "Replace the need for the final exam", "Test memorization of module titles only"], 1),
    q("The course as a whole is best summarized as teaching students to:",
      ["Memorize more facts for school", "Take deliberate control of how they learn and think, rather than relying on cramming, guessing, or vague intentions", "Avoid ever making mistakes", "Finish schoolwork faster regardless of understanding"], 1),
]

FINAL_EXAM_QUESTIONS = [
    q("Cramming the night before a test mostly produces:",
      ["Long-term mastery", "Short-term memory that fades quickly", "Guaranteed understanding", "A permanent skill"], 1),
    q("Active recall means:",
      ["Re-reading notes repeatedly", "Testing yourself on material from memory", "Highlighting text", "Listening passively"], 1),
    q("A lazy question is one that:",
      ["Shows deep thought and effort", "Can be answered without real thinking", "Uses the 5 Whys", "Always takes a long time to ask"], 1),
    q("The 5 Whys technique is used to:",
      ["Memorize vocabulary", "Find the root cause behind a surface-level problem", "Grade assignments", "Format an essay"], 1),
    q("A learning gap is:",
      ["A school break", "The difference between what you know and what you need to know", "A grade", "A certificate requirement"], 1),
    q("A good learning goal should be:",
      ["Vague and open-ended", "Specific, time-bound, and realistic", "As big as possible with no plan", "Decided by someone else entirely"], 1),
    q("Previewing a chapter by turning its headings into questions before reading it closely is called:",
      ["Cramming", "Reading with a purpose", "A false cause", "Chunking"], 1),
    q("Writing notes in your own words, instead of copying sentences, is better mainly because it:",
      ["Takes less time", "Forces you to actually process and understand the idea", "Looks neater", "Is required by law"], 1),
    q("The forgetting curve describes how:",
      ["Memory improves automatically the longer you wait", "New information fades quickly unless it's reviewed", "Cramming is the most effective method", "Forgetting only happens to difficult subjects"], 1),
    q("Chunking means:",
      ["Memorizing one giant block at once", "Breaking a long list into smaller, grouped pieces", "A type of final exam", "Ignoring hard material"], 1),
    q("A fact differs from an opinion mainly because a fact:",
      ["Is always popular", "Can be checked and verified against evidence", "Can never be questioned", "Is the same as a strong opinion"], 1),
    q("Before accepting a claim, a critical thinker should first ask:",
      ["Who shared it first?", "What evidence actually supports it?", "How many people liked it?", "Is it short and catchy?"], 1),
    q("Confirmation bias is the tendency to:",
      ["Seek out evidence that challenges your beliefs", "Favor information that confirms what you already believe", "Never hold an opinion", "Always be objectively correct"], 1),
    q("A strawman argument involves:",
      ["Fairly restating an opponent's point", "Misrepresenting an argument to make it easier to attack", "Providing strong supporting evidence", "Asking a clarifying question"], 1),
    q("Before solving a problem, the most important first step is to:",
      ["Jump straight to a solution", "Define the actual problem precisely", "Avoid thinking about it", "Let someone else define it"], 1),
    q("The define-plan-try-review cycle is best summarized as:",
      ["Solve once and never check the result", "Define the problem, plan an approach, try it, then review and adjust", "Only plan, never act", "Review before defining anything"], 1),
    q("What's commonly called 'multitasking' is usually, in reality:",
      ["Full attention on two things at once", "Rapid task-switching, which is slower and more error-prone", "More efficient than single-tasking", "A form of spaced repetition"], 1),
    q("The Pomodoro technique involves:",
      ["One long uninterrupted session", "Short focused work sprints followed by short breaks", "A memory trick using acronyms", "A type of certificate"], 1),
    q("Receiving feedback well mainly requires:",
      ["Treating all feedback as a personal attack", "Separating feedback about your work from feedback about your self-worth", "Rejecting criticism automatically", "Agreeing with everything automatically"], 1),
    q("Specific feedback beats vague feedback like 'this is bad' mainly because specific feedback:",
      ["Is more insulting", "Tells the person exactly what to look at and improve", "Takes longer to give", "Avoids giving any direction"], 1),
    q("A growth mindset is the belief that:",
      ["Ability is fixed at birth", "Ability can grow through effort, strategy, and practice", "Only natural talent matters", "Mistakes should always be avoided"], 1),
    q("A good retrospective on a mistake should end with:",
      ["No real conclusion", "One concrete, specific change to try next time", "A list of excuses", "A decision to quit entirely"], 1),
    q("This course's techniques work best when treated as:",
      ["Separate, unrelated tricks", "One connected system that reinforces itself across how you learn", "Optional extras with no real connection", "Facts to memorize but never apply"], 1),
    q("The overall point of this course is to teach students to:",
      ["Memorize more facts", "Take deliberate control of how they learn and think, rather than relying on cramming or vague intentions", "Avoid asking questions in class", "Finish homework faster regardless of understanding"], 1),
]


def add_quiz(db, quiz_type, questions, pass_mark=70.0, max_retakes=None, **kwargs):
    quiz = models.Quiz(type=quiz_type, pass_mark_percent=pass_mark, max_retakes=max_retakes, **kwargs)
    db.add(quiz)
    db.flush()
    for item in questions:
        db.add(models.Question(quiz_id=quiz.id, text=item["text"],
                                choices=item["choices"], correct_index=item["correct_index"]))
    return quiz


def _demo_password():
    """The password this script gives every demo account.

    Returns (password, was_generated).

    Local SQLite -- the zero-setup default when DATABASE_URL isn't set --
    is a throwaway file on this machine, not reachable over a network, so a
    fixed well-known password is fine there and keeps "just clone and run"
    working.

    Any other database (Postgres, including Render's) is assumed reachable
    from the internet, so the well-known local password is refused outright
    -- it's printed in this repo's own README, so seeding a remote database
    with it would hand out admin access to anyone who's read the code. Set
    SEED_DEMO_PASSWORD to choose the password explicitly, or leave it unset
    to get a random one generated and printed once (not saved anywhere else
    -- copy it down when seed() prints it).
    """
    if DATABASE_URL.startswith("sqlite"):
        return "password123", False

    override = os.environ.get("SEED_DEMO_PASSWORD")
    if override:
        if override == "password123":
            sys.exit(
                "SEED_DEMO_PASSWORD is set to 'password123' -- that's the "
                "well-known local-demo password printed in this repo's own "
                "README. Refusing to seed a non-SQLite database with it. "
                "Set SEED_DEMO_PASSWORD to a real password instead."
            )
        return override, False

    return secrets.token_urlsafe(18), True


def seed():
    if not inspect(engine).has_table("courses"):
        sys.exit(
            "The database has no tables yet. Create the schema first with:\n"
            "    alembic upgrade head\n"
            "then run this script again."
        )
    db = SessionLocal()

    if db.query(models.Course).filter_by(title="Learning How to Learn & Think").first():
        print("Already seeded.")
        db.close()
        return

    course = models.Course(title="Learning How to Learn & Think", track="Grade 9-10", duration_weeks=12)
    db.add(course)
    db.flush()

    # ---- Module 1 ----
    m1 = models.Module(course_id=course.id, week_number=1, title="How Learning Actually Works")
    db.add(m1)
    db.flush()

    c1 = models.Chapter(module_id=m1.id, order_index=1, title="Why Cramming Doesn't Work",
                         video_url="https://www.youtube.com/watch?v=O96fE1E-rf8",
                         lesson_content="Cramming the night before a test can feel productive, but most of "
                         "what you cram fades within days because your brain never has to retrieve it again. "
                         "Spaced repetition -- reviewing material at increasing intervals over days or weeks -- "
                         "works better because each review forces your brain to retrieve the information again, "
                         "which is what actually strengthens memory.")
    db.add(c1)
    db.flush()
    c1.quiz = add_quiz(db, "chapter", CHAPTER_1_1_QUESTIONS, chapter_id=c1.id)

    c2 = models.Chapter(module_id=m1.id, order_index=2, title="Active Recall vs Re-reading",
                         video_url="https://www.youtube.com/watch?v=_X0mgOOSpLU",
                         lesson_content="Re-reading your notes feels easy, and that ease can be mistaken for "
                         "actually knowing the material. Active recall -- closing your notes and trying to "
                         "write down or say everything you remember, then checking what you missed -- is a "
                         "slower, harder-feeling process that produces much stronger memory, because it tests "
                         "retrieval instead of just re-exposing you to the words.")
    db.add(c2)
    db.flush()
    c2.quiz = add_quiz(db, "chapter", CHAPTER_1_2_QUESTIONS, chapter_id=c2.id)

    a1 = models.Assignment(module_id=m1.id, title="Learning Experiment",
                            description="Pick one subject you're currently studying. For 3 days in a row, "
                            "instead of re-reading your notes, close them and write down everything you "
                            "remember about the topic (active recall), then check what you missed. On day 4, "
                            "write a half-page reflection: what did active recall reveal about gaps in your "
                            "understanding that re-reading would have hidden?")
    db.add(a1)
    db.flush()
    add_quiz(db, "module", MODULE_1_EXAM_QUESTIONS, module_id=m1.id, max_retakes=2)

    # ---- Module 2 ----
    m2 = models.Module(course_id=course.id, week_number=2, title="Asking Better Questions")
    db.add(m2)
    db.flush()

    c3 = models.Chapter(module_id=m2.id, order_index=1, title="Good Questions vs Lazy Questions",
                         video_url="https://www.youtube.com/watch?v=yOgAbKJGrTA",
                         lesson_content="A lazy question can be answered without any real thinking -- 'what's "
                         "the answer?' or a yes/no with no follow-up. A good question is specific and shows the "
                         "asker already tried to think it through: 'Why does this method work better than that "
                         "one in this specific case?' Turning a lazy question into a good one is usually just a "
                         "matter of asking why or how, instead of what.")
    db.add(c3)
    db.flush()
    c3.quiz = add_quiz(db, "chapter", CHAPTER_2_1_QUESTIONS, chapter_id=c3.id)

    c4 = models.Chapter(module_id=m2.id, order_index=2, title="The 5 Whys Technique",
                         video_url="https://www.youtube.com/watch?v=TjPFZaMe2yw",
                         lesson_content="The 5 Whys technique finds the root cause of a problem by asking "
                         "'why' repeatedly -- about 5 times, as a rough guide. Example: 'I failed the test.' "
                         "Why? 'I didn't study enough.' Why? 'I ran out of time.' Why? 'I was managing time "
                         "poorly that week.' Why? 'I didn't have a study schedule.' Why? 'I never built one.' "
                         "The root cause -- no study schedule -- is very different from the first answer.")
    db.add(c4)
    db.flush()
    c4.quiz = add_quiz(db, "chapter", CHAPTER_2_2_QUESTIONS, chapter_id=c4.id)

    a2 = models.Assignment(module_id=m2.id, title="Root Cause Finder",
                            description="Pick a real problem in your own life, school, or community (for "
                            "example: 'I'm always late to class'). Apply the 5 Whys technique in writing, "
                            "asking why at least 5 times until you reach a root cause. Write one sentence on "
                            "how the root cause differs from your first assumption.")
    db.add(a2)
    db.flush()
    add_quiz(db, "module", MODULE_2_EXAM_QUESTIONS, module_id=m2.id, max_retakes=2)

    # ---- Module 3 ----
    m3 = models.Module(course_id=course.id, week_number=3, title="Building a Personal Learning Plan")
    db.add(m3)
    db.flush()

    c5 = models.Chapter(module_id=m3.id, order_index=1, title="Finding Your Learning Gaps",
                         video_url="https://www.youtube.com/watch?v=eVajQPuRmk8",
                         lesson_content="A learning gap is the difference between what you know now and what "
                         "you need to know. Find gaps by testing yourself honestly, noticing which topics make "
                         "you hesitate, and asking: 'Could I teach this to someone else right now?' If not, "
                         "that's a gap worth naming.")
    db.add(c5)
    db.flush()
    c5.quiz = add_quiz(db, "chapter", CHAPTER_3_1_QUESTIONS, chapter_id=c5.id)

    c6 = models.Chapter(module_id=m3.id, order_index=2, title="Setting a Learning Goal You'll Actually Keep",
                         lesson_content="A good learning goal is specific (what exactly), time-bound (by when), "
                         "and realistic for the time you actually have. 'Get better at math' is vague and can't "
                         "be checked. 'Practice 10 algebra problems a day for 2 weeks' is specific, trackable, "
                         "and realistic.")
    db.add(c6)
    db.flush()
    c6.quiz = add_quiz(db, "chapter", CHAPTER_3_2_QUESTIONS, chapter_id=c6.id)

    a3 = models.Assignment(module_id=m3.id, title="My Learning Plan",
                            description="Write your own 4-week personal learning plan. Pick one subject or "
                            "skill, state your current learning gap in one sentence, then write a specific, "
                            "time-bound, realistic goal (like the example above) and one way you'll check each "
                            "week whether you're on track.")
    db.add(a3)
    db.flush()
    add_quiz(db, "module", MODULE_3_EXAM_QUESTIONS, module_id=m3.id, max_retakes=2)

    # ---- Module 4 ----
    m4 = models.Module(course_id=course.id, week_number=4, title="Reading & Note-Taking That Actually Works")
    db.add(m4)
    db.flush()

    c7 = models.Chapter(module_id=m4.id, order_index=1, title="Reading With a Purpose",
                         lesson_content="Reading a chapter start to finish with nothing specific in mind gives your "
                         "brain very little to hold onto. Previewing first -- skimming the headings and turning each "
                         "one into a question you want answered -- gives the reading a job to do. 'The Causes of "
                         "World War I' becomes 'What actually caused it, and which cause mattered most?' Reading to "
                         "answer a question you asked yourself is far more active than reading just to get to the "
                         "end of the page.")
    db.add(c7)
    db.flush()
    c7.quiz = add_quiz(db, "chapter", CHAPTER_4_1_QUESTIONS, chapter_id=c7.id)

    c8 = models.Chapter(module_id=m4.id, order_index=2, title="Notes You'll Actually Use Later",
                         video_url="https://www.youtube.com/watch?v=VlKfihm2MN4",
                         lesson_content="Copying sentences word-for-word into a notebook feels productive but skips "
                         "the step that actually builds understanding: processing the idea in your own words. Good "
                         "notes are organized around the questions you asked before reading, written in language "
                         "you'd actually use, and end with a short summary that forces you to say what mattered "
                         "most. Reviewing and rewriting those notes shortly after taking them is itself a form of "
                         "active recall and spaced review while the material is still fresh.")
    db.add(c8)
    db.flush()
    c8.quiz = add_quiz(db, "chapter", CHAPTER_4_2_QUESTIONS, chapter_id=c8.id)

    a4 = models.Assignment(module_id=m4.id, title="My Note System",
                            description="Pick a chapter or lesson from any subject. Before reading, write 3 "
                            "questions you want it to answer. Read it, then take notes in your own words organized "
                            "under those 3 questions -- not copied sentences. Finish with a 2-sentence summary of "
                            "what mattered most.")
    db.add(a4)
    db.flush()
    add_quiz(db, "module", MODULE_4_EXAM_QUESTIONS, module_id=m4.id, max_retakes=2)

    # ---- Module 5 ----
    m5 = models.Module(course_id=course.id, week_number=5, title="Remembering What You Learn")
    db.add(m5)
    db.flush()

    c9 = models.Chapter(module_id=m5.id, order_index=1, title="Why We Forget",
                         lesson_content="The forgetting curve describes how quickly new information fades once "
                         "you've learned it, unless you review it again. The fastest fading happens soon after you "
                         "first learn something -- which is exactly when a review resets the curve and slows the "
                         "next fade. This is the same idea behind spaced repetition from Week 1, seen from the "
                         "other direction: review isn't optional extra effort, it's what fights the natural rate "
                         "at which your brain lets go of information it hasn't needed again yet.")
    db.add(c9)
    db.flush()
    c9.quiz = add_quiz(db, "chapter", CHAPTER_5_1_QUESTIONS, chapter_id=c9.id)

    c10 = models.Chapter(module_id=m5.id, order_index=2, title="Tricks for Remembering",
                          lesson_content="Chunking breaks a long list into smaller, grouped pieces -- a phone "
                          "number split into 555-123-4567 instead of one long string of digits is easier to hold "
                          "in memory. Mnemonics, like an acronym or a short story, give information a memorable "
                          "hook. And elaboration -- connecting a new fact to something you already understand well "
                          "-- gives the new information an existing place to attach to in memory, instead of "
                          "floating alone with nothing to hold onto.")
    db.add(c10)
    db.flush()
    c10.quiz = add_quiz(db, "chapter", CHAPTER_5_2_QUESTIONS, chapter_id=c10.id)

    a5 = models.Assignment(module_id=m5.id, title="Memory Trick in Action",
                            description="Pick a list of at least 7 items you actually need to memorize (vocabulary, "
                            "formulas, historical dates). Build a mnemonic or a chunking strategy for it and write "
                            "it down. Test yourself on the list a full day later, and report how well the trick "
                            "worked.")
    db.add(a5)
    db.flush()
    add_quiz(db, "module", MODULE_5_EXAM_QUESTIONS, module_id=m5.id, max_retakes=2)

    # ---- Module 6 ----
    m6 = models.Module(course_id=course.id, week_number=6, title="Thinking Critically About Information")
    db.add(m6)
    db.flush()

    c11 = models.Chapter(module_id=m6.id, order_index=1, title="Fact, Opinion, and Claims",
                          lesson_content="A fact can be checked and verified against evidence -- 'this city has 3 "
                          "million people.' An opinion is a judgment or preference that isn't simply true or false "
                          "-- 'this is the best city to live in.' Treating a repeated claim as true just because "
                          "'everyone says so' is a common mistake: popularity is not the same thing as evidence, "
                          "and repetition alone never makes a claim factually correct.")
    db.add(c11)
    db.flush()
    c11.quiz = add_quiz(db, "chapter", CHAPTER_6_1_QUESTIONS, chapter_id=c11.id)

    c12 = models.Chapter(module_id=m6.id, order_index=2, title="Checking the Evidence",
                          lesson_content="Before accepting a claim, ask what evidence actually supports it, and "
                          "consider who is making it and what they might gain if it's believed -- not to "
                          "automatically dismiss them, but to notice a possible bias shaping how the claim is "
                          "presented. A single example is rarely enough to prove a broad, general claim; strong "
                          "evidence usually looks like multiple, checkable examples or data pointing the same "
                          "direction.")
    db.add(c12)
    db.flush()
    c12.quiz = add_quiz(db, "chapter", CHAPTER_6_2_QUESTIONS, chapter_id=c12.id)

    a6 = models.Assignment(module_id=m6.id, title="Claim Checker",
                            description="Find a claim from social media, the news, or a family conversation. "
                            "Identify whether it's a fact or an opinion, what evidence (if any) backs it, and who "
                            "is making the claim. Write 3 sentences evaluating how strong the evidence actually "
                            "is.")
    db.add(a6)
    db.flush()
    add_quiz(db, "module", MODULE_6_EXAM_QUESTIONS, module_id=m6.id, max_retakes=2)

    # ---- Module 7 ----
    m7 = models.Module(course_id=course.id, week_number=7, title="Spotting Bad Reasoning")
    db.add(m7)
    db.flush()

    c13 = models.Chapter(module_id=m7.id, order_index=1, title="Common Thinking Traps",
                          video_url="https://www.youtube.com/watch?v=vKA4w2O61Xo",
                          lesson_content="Confirmation bias is the tendency to seek out and favor information that "
                          "confirms what you already believe, while overlooking what challenges it. Jumping to a "
                          "broad conclusion from a very small sample is a related trap: 'I met two rude people "
                          "from that city, so everyone there must be rude' draws a sweeping conclusion from far "
                          "too little evidence. Being aware of both traps doesn't mean distrusting everything -- it "
                          "means remembering to also look for what might challenge your current belief.")
    db.add(c13)
    db.flush()
    c13.quiz = add_quiz(db, "chapter", CHAPTER_7_1_QUESTIONS, chapter_id=c13.id)

    c14 = models.Chapter(module_id=m7.id, order_index=2, title="Weak Arguments",
                          lesson_content="A strawman argument misrepresents someone's point to make it easier to "
                          "attack -- responding to 'we should improve public transportation' with 'so you want to "
                          "ban all cars?!' twists the original idea into something nobody actually said. False "
                          "cause reasoning assumes that because B happened after A, A must have caused B -- 'sales "
                          "went up the week I wore my lucky socks, so the socks caused it' ignores every other "
                          "explanation that could also fit.")
    db.add(c14)
    db.flush()
    c14.quiz = add_quiz(db, "chapter", CHAPTER_7_2_QUESTIONS, chapter_id=c14.id)

    a7 = models.Assignment(module_id=m7.id, title="Find the Flaw",
                            description="Find an argument -- from an ad, a debate, or a social media post -- that "
                            "contains one of this module's reasoning traps (confirmation bias, strawman, or false "
                            "cause). Name the trap, and rewrite the argument in a stronger, fairer form.")
    db.add(a7)
    db.flush()
    add_quiz(db, "module", MODULE_7_EXAM_QUESTIONS, module_id=m7.id, max_retakes=2)

    # ---- Module 8 ----
    m8 = models.Module(course_id=course.id, week_number=8, title="Solving Problems Step by Step")
    db.add(m8)
    db.flush()

    c15 = models.Chapter(module_id=m8.id, order_index=1, title="Breaking Down a Big Problem",
                          video_url="https://www.youtube.com/watch?v=8GQZuzIdeQQ",
                          lesson_content="Before trying to solve anything, define the actual problem precisely. "
                          "'My grades are bad' is too vague to act on; 'I'm scoring under 60% specifically on "
                          "timed math tests' names something you can actually work on. Once a problem is defined "
                          "precisely, breaking it into smaller parts makes each part easier to tackle than trying "
                          "to solve the whole thing in one move.")
    db.add(c15)
    db.flush()
    c15.quiz = add_quiz(db, "chapter", CHAPTER_8_1_QUESTIONS, chapter_id=c15.id)

    c16 = models.Chapter(module_id=m8.id, order_index=2, title="Plan, Try, Review",
                          lesson_content="A simple, repeatable cycle: define the problem, plan an approach, try "
                          "it, then review what worked and what didn't before adjusting. This connects back to the "
                          "5 Whys from Week 2 -- both techniques involve digging past the surface instead of "
                          "reacting to the first thing you notice. A failed first attempt isn't a dead end; it's "
                          "information for the next round of the cycle.")
    db.add(c16)
    db.flush()
    c16.quiz = add_quiz(db, "chapter", CHAPTER_8_2_QUESTIONS, chapter_id=c16.id)

    a8 = models.Assignment(module_id=m8.id, title="Solve a Real Problem",
                            description="Pick a real, small problem in your own life. Define it precisely in one "
                            "sentence, break it into 3 smaller parts, try one approach to one part, and write what "
                            "you learned from reviewing the result.")
    db.add(a8)
    db.flush()
    add_quiz(db, "module", MODULE_8_EXAM_QUESTIONS, module_id=m8.id, max_retakes=2)

    # ---- Module 9 ----
    m9 = models.Module(course_id=course.id, week_number=9, title="Focus in a Distracted World")
    db.add(m9)
    db.flush()

    c17 = models.Chapter(module_id=m9.id, order_index=1, title="Why Focus Is Hard",
                          lesson_content="What people call 'multitasking' is usually rapid task-switching, which "
                          "is slower and more error-prone than giving one thing full attention. Phone "
                          "notifications are built, in part, to grab attention as effectively as possible -- which "
                          "is why checking your phone every few minutes while studying repeatedly breaks and "
                          "rebuilds focus rather than costing nothing. Sustained focus feels hard today partly "
                          "because much of the modern environment is actively designed to interrupt it.")
    db.add(c17)
    db.flush()
    c17.quiz = add_quiz(db, "chapter", CHAPTER_9_1_QUESTIONS, chapter_id=c17.id)

    c18 = models.Chapter(module_id=m9.id, order_index=2, title="Building a Focus Habit",
                          video_url="https://www.youtube.com/watch?v=wtl5UrrgU8c",
                          lesson_content="The Pomodoro technique breaks work into short focused sprints -- 25 "
                          "minutes, say -- followed by a short break that lets attention reset before the next "
                          "sprint. Designing your environment to remove distractions before you start, like "
                          "leaving your phone in another room, works more reliably than relying on willpower alone "
                          "to resist checking it in the moment. A focus habit is a repeatable structure, not a "
                          "harder effort of will every single time.")
    db.add(c18)
    db.flush()
    c18.quiz = add_quiz(db, "chapter", CHAPTER_9_2_QUESTIONS, chapter_id=c18.id)

    a9 = models.Assignment(module_id=m9.id, title="Focus Experiment",
                            description="Run 3 Pomodoro sessions (25 minutes focused, 5 minute break) on one task "
                            "this week. Log how many times you got distracted in each session, and write what "
                            "changed between session 1 and session 3.")
    db.add(a9)
    db.flush()
    add_quiz(db, "module", MODULE_9_EXAM_QUESTIONS, module_id=m9.id, max_retakes=2)

    # ---- Module 10 ----
    m10 = models.Module(course_id=course.id, week_number=10, title="Using Feedback to Get Better")
    db.add(m10)
    db.flush()

    c19 = models.Chapter(module_id=m10.id, order_index=1, title="Receiving Feedback Well",
                          video_url="https://www.youtube.com/watch?v=0YNeyBANrTI",
                          lesson_content="Receiving feedback well means separating feedback about your work from "
                          "feedback about your worth as a person. Hearing 'this paragraph is confusing' and "
                          "concluding 'I'm a bad writer forever' collapses a specific, fixable comment into a "
                          "permanent judgment about yourself. Treating feedback as information rather than an "
                          "attack -- and resisting the urge to get defensive -- makes it far easier to actually use "
                          "what's useful in it.")
    db.add(c19)
    db.flush()
    c19.quiz = add_quiz(db, "chapter", CHAPTER_10_1_QUESTIONS, chapter_id=c19.id)

    c20 = models.Chapter(module_id=m10.id, order_index=2, title="Giving Feedback That Helps",
                          lesson_content="Specific feedback -- 'the intro doesn't explain why this matters' -- "
                          "tells someone exactly what to look at, where vague feedback like 'this is bad' gives "
                          "them nothing to act on. The same goes for vague praise: 'good job' doesn't say what "
                          "worked, so it can't be repeated on purpose. Good feedback is honest about the work "
                          "while staying considerate of the person, and focuses on the work itself rather than "
                          "their character.")
    db.add(c20)
    db.flush()
    c20.quiz = add_quiz(db, "chapter", CHAPTER_10_2_QUESTIONS, chapter_id=c20.id)

    a10 = models.Assignment(module_id=m10.id, title="Feedback Exchange",
                             description="Share a piece of your own work with someone and ask for specific "
                             "feedback on one part. Write down what they say without getting defensive. Then give "
                             "specific, honest feedback on something of theirs in return.")
    db.add(a10)
    db.flush()
    add_quiz(db, "module", MODULE_10_EXAM_QUESTIONS, module_id=m10.id, max_retakes=2)

    # ---- Module 11 ----
    m11 = models.Module(course_id=course.id, week_number=11, title="Learning From Mistakes")
    db.add(m11)
    db.flush()

    c21 = models.Chapter(module_id=m11.id, order_index=1, title="Growth Mindset",
                          video_url="https://www.youtube.com/watch?v=phgjouv0BUA",
                          lesson_content="A growth mindset is the belief that ability can grow through effort, "
                          "strategy, and practice. A fixed mindset treats failure as proof you simply aren't "
                          "capable, full stop. The difference matters most after something goes wrong: a growth "
                          "mindset asks 'what specifically can I change next time?' where a fixed mindset settles "
                          "for 'I'm just bad at this, there's no point trying.'")
    db.add(c21)
    db.flush()
    c21.quiz = add_quiz(db, "chapter", CHAPTER_11_1_QUESTIONS, chapter_id=c21.id)

    c22 = models.Chapter(module_id=m11.id, order_index=2, title="Running Your Own Retrospective",
                          video_url="https://www.youtube.com/watch?v=R1vskiVDwl4",
                          lesson_content="After a mistake, a real retrospective names specifically what happened, "
                          "why it happened, and one concrete change for next time -- not a vague 'I'll just try "
                          "harder.' Using the 5 Whys from Week 2 helps dig past the first surface explanation to "
                          "find what actually caused the mistake. A good retrospective turns a bad feeling into "
                          "one specific, useful lesson instead of just moving on.")
    db.add(c22)
    db.flush()
    c22.quiz = add_quiz(db, "chapter", CHAPTER_11_2_QUESTIONS, chapter_id=c22.id)

    a11 = models.Assignment(module_id=m11.id, title="Mistake Retrospective",
                             description="Pick a recent mistake or failure (a bad grade, a missed deadline, "
                             "something that didn't work). Write what happened, use the 5 Whys to find the "
                             "specific reason it happened, and name one concrete change for next time.")
    db.add(a11)
    db.flush()
    add_quiz(db, "module", MODULE_11_EXAM_QUESTIONS, module_id=m11.id, max_retakes=2)

    # ---- Module 12 ----
    m12 = models.Module(course_id=course.id, week_number=12, title="Becoming Your Own Teacher")
    db.add(m12)
    db.flush()

    c23 = models.Chapter(module_id=m12.id, order_index=1, title="Putting the Pieces Together",
                          video_url="https://www.youtube.com/watch?v=1mLQFm3wEfw",
                          lesson_content="This course's ideas -- spaced repetition and active recall, asking good "
                          "questions, learning gaps and goals, reading and note-taking, memory tricks, checking "
                          "evidence, spotting reasoning traps, breaking down problems, focus habits, feedback, and "
                          "learning from mistakes -- work best as one connected system, not a list of separate "
                          "tricks. Active recall and spaced repetition reinforce each other directly; the 5 Whys "
                          "supports both problem-solving and honest retrospectives. Seeing the connections is what "
                          "makes the whole course more useful than any single piece of it.")
    db.add(c23)
    db.flush()
    c23.quiz = add_quiz(db, "chapter", CHAPTER_12_1_QUESTIONS, chapter_id=c23.id)

    c24 = models.Chapter(module_id=m12.id, order_index=2, title="Updating Your Learning Plan",
                          lesson_content="A learning plan written once in Week 3 and never revisited misses the "
                          "chance to improve with everything learned since. Becoming your own teacher means taking "
                          "deliberate, ongoing control of how you learn -- revising your plan as you learn more "
                          "about how you learn, instead of treating it as a one-time assignment. Checking in on "
                          "your own system a month later, the same way you'd run a retrospective on a mistake, is "
                          "what keeps the plan actually useful.")
    db.add(c24)
    db.flush()
    c24.quiz = add_quiz(db, "chapter", CHAPTER_12_2_QUESTIONS, chapter_id=c24.id)

    a12 = models.Assignment(module_id=m12.id, title="My Learning System",
                             description="Write your own one-page 'how I learn' system: the 3-4 techniques from "
                             "this course you'll actually keep using, and how you'll check in a month whether it's "
                             "working. Revise your Week 3 learning plan in light of everything you've learned "
                             "since.")
    db.add(a12)
    db.flush()
    add_quiz(db, "module", MODULE_12_EXAM_QUESTIONS, module_id=m12.id, max_retakes=2)

    # ---- Final exam ----
    add_quiz(db, "final", FINAL_EXAM_QUESTIONS, course_id=course.id, max_retakes=2)

    # ---- People ----
    # One demo account per role, with a real password so each can log in
    # through POST /auth/login exactly like a real signup.
    DEMO_PASSWORD, password_was_generated = _demo_password()
    pw = hash_password(DEMO_PASSWORD)

    school = models.School(name="Demo School", contact_email="office@gobez-demo.com")
    db.add(school)
    db.flush()

    facilitator = models.User(
        name="Facilitator Hanna", role="facilitator", contact="hanna@example.org",
        email="facilitator@gobez-demo.com", hashed_password=pw, school_id=school.id,
    )
    db.add(facilitator)
    db.flush()

    cohort = models.Cohort(
        track="Grade 9-10", start_date=datetime.now(timezone.utc),
        facilitator_id=facilitator.id, school_id=school.id,
    )
    db.add(cohort)
    db.flush()

    student = models.User(
        name="Demo Student", role="student", contact="student@example.org", cohort_id=cohort.id,
        email="student@gobez-demo.com", hashed_password=pw, school_id=school.id,
    )
    db.add(student)
    db.flush()

    parent = models.User(
        name="Demo Parent", role="parent", contact="parent@example.org", parent_of_id=student.id,
        email="parent@gobez-demo.com", hashed_password=pw,
    )
    db.add(parent)
    db.flush()

    admin_user = models.User(
        name="Admin Lead", role="admin", contact="admin@example.org",
        email="admin@gobez-demo.com", hashed_password=pw,
    )
    db.add(admin_user)

    school_admin_user = models.User(
        name="School Admin Selam", role="school_admin", contact="selam@example.org",
        email="schooladmin@gobez-demo.com", hashed_password=pw, school_id=school.id,
    )
    db.add(school_admin_user)

    db.commit()
    print(
        f"Seeded course id={course.id}, school id={school.id}, student id={student.id}, "
        f"facilitator id={facilitator.id}, cohort id={cohort.id}, "
        f"admin id={admin_user.id}, school_admin id={school_admin_user.id}"
    )
    if password_was_generated:
        print(
            f"Generated a random password for every demo account below -- "
            f"it is NOT stored anywhere, so copy it now: {DEMO_PASSWORD}"
        )
    else:
        print(f"Demo login credentials (password is '{DEMO_PASSWORD}' for all of them):")
    print(f"  Student:     student@gobez-demo.com")
    print(f"  Facilitator: facilitator@gobez-demo.com")
    print(f"  Parent:      parent@gobez-demo.com")
    print(f"  Admin:       admin@gobez-demo.com")
    print(f"  School admin: schooladmin@gobez-demo.com  (scoped to '{school.name}')")
    db.close()


if __name__ == "__main__":
    seed()
