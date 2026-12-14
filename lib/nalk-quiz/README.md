# nalk-quiz

Multiple-choice questions for a course, a plugin of [nalk](../README.md):

- one bank of questions, one YAML file per category (`quiz/<category>.yaml`),
  each question with its difficulty, its sources (slides, practicals,
  papers) and a `checked` flag (LLM-generated questions are reviewed);
- `nalk quiz check`: the questions' format, their sources, what exams can
  draw from.

The format: `src/nalk_quiz/bank.py`; the settings (`quiz:` in course.yaml):
`src/nalk_quiz/settings.py`; the sources' targets (slide labels, notebook
anchors): `src/nalk_quiz/targets.py`.
