import { useState } from 'react';
import { Card, PageHeader, TabBar } from '../../components/ui';
import { QUIZ_SETS, TOTAL_QUIZ_QUESTIONS, type QuizSet } from '../../content/quizzes';
import { scoreQuiz } from '../../lib/helpers';

export function LearnPage() {
  const [active, setActive] = useState<string>(QUIZ_SETS[0].id);
  const set = QUIZ_SETS.find((s) => s.id === active) ?? QUIZ_SETS[0];

  return (
    <>
      <PageHeader
        eyebrow="Check My Understanding"
        title="Learn"
        subtitle={`${QUIZ_SETS.length} quiz sets and ${TOTAL_QUIZ_QUESTIONS} questions on the architecture, agents, tools, knowledge, security, memory, operations and deployment of this project.`}
      />
      <TabBar
        label="Quiz sets"
        tabs={QUIZ_SETS.map((s) => ({ id: s.id, label: s.title }))}
        active={set.id}
        onChange={setActive}
      />
      <QuizPlayer key={set.id} set={set} />
    </>
  );
}

const LETTERS = ['A', 'B', 'C', 'D'];

export function QuizPlayer({ set }: { set: QuizSet }) {
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [finished, setFinished] = useState(false);
  const total = set.questions.length;
  const score = scoreQuiz(set.questions, answers);

  const choose = (questionId: string, index: number) => {
    if (answers[questionId] !== undefined) return;
    const next = { ...answers, [questionId]: index };
    setAnswers(next);
    if (scoreQuiz(set.questions, next).complete) setFinished(true);
  };

  const retry = () => {
    setAnswers({});
    setFinished(false);
  };

  return (
    <Card title={set.title} aside={<span className="small muted">{total} questions</span>}>
      <div className="small muted" style={{ marginBottom: 6 }}>
        Answered {score.answered} of {total}
      </div>
      <div
        className="quiz-progress"
        role="progressbar"
        aria-label="Quiz progress"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={score.answered}
      >
        <div className="quiz-progress-fill" style={{ width: `${(score.answered / total) * 100}%` }} />
      </div>

      {finished && (
        <div className="card enter" style={{ textAlign: 'center', margin: '12px 0 18px' }} aria-live="polite">
          <div className="score-ring">{score.percent}%</div>
          <p>
            You got <strong>{score.correct}</strong> of {score.total} correct.
          </p>
          <button type="button" className="btn btn-primary" onClick={retry}>Retry this set</button>
        </div>
      )}

      <ol className="stack" style={{ listStyle: 'none', padding: 0 }}>
        {set.questions.map((q, qi) => {
          const picked = answers[q.id];
          const answered = picked !== undefined;
          return (
            <li key={q.id} className="enter" style={{ animationDelay: `${Math.min(qi, 10) * 50}ms` }}>
              <fieldset style={{ border: 'none', padding: 0, margin: 0 }}>
                <legend style={{ fontWeight: 600, marginBottom: 8 }}>
                  {qi + 1}. {q.question}
                </legend>
                {q.options.map((opt, oi) => {
                  const cls = !answered
                    ? ''
                    : oi === q.answer
                      ? 'option-correct'
                      : oi === picked
                        ? 'option-wrong'
                        : '';
                  return (
                    <button
                      key={oi}
                      type="button"
                      className={`option ${cls}`}
                      disabled={answered}
                      onClick={() => choose(q.id, oi)}
                      aria-label={`${LETTERS[oi]}. ${opt}${answered && oi === q.answer ? ' (correct answer)' : ''}`}
                    >
                      <span className="option-letter" aria-hidden="true">{LETTERS[oi]}</span>
                      <span>{opt}</span>
                    </button>
                  );
                })}
                {answered && (
                  <div className="explain" role="note">
                    <strong>{picked === q.answer ? 'Correct.' : 'Not quite.'}</strong> {q.explanation}
                  </div>
                )}
              </fieldset>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
