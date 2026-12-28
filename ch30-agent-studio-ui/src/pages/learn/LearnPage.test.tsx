import { fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LearnPage } from './LearnPage';
import { QUIZ_SETS, TOTAL_QUIZ_QUESTIONS } from '../../content/quizzes';
import { renderWithProviders } from '../../test/render';

/** The option buttons of the question at `index`, in order A to D. */
function optionsFor(index: number): HTMLButtonElement[] {
  const items = Array.from(document.querySelectorAll('ol > li'));
  return Array.from(items[index].querySelectorAll<HTMLButtonElement>('button.option'));
}

describe('LearnPage', () => {
  it('shows the quiz sets, the total question count and the first set', () => {
    renderWithProviders(<LearnPage />);
    expect(screen.getByText(`${QUIZ_SETS.length} quiz sets and ${TOTAL_QUIZ_QUESTIONS} questions on the architecture, agents, tools, knowledge, security, memory, operations and deployment of this project.`)).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Platform architecture' }).getAttribute('aria-selected')).toBe('true');
    expect(screen.getByText(`Answered 0 of ${QUIZ_SETS[0].questions.length}`)).toBeTruthy();
  });

  it('marks a wrong answer and reveals the correct one with its explanation', () => {
    renderWithProviders(<LearnPage />);
    const question = QUIZ_SETS[0].questions[0];
    fireEvent.click(optionsFor(0)[0]);
    expect(screen.getByText('Not quite.')).toBeTruthy();
    expect(screen.getByText(question.explanation)).toBeTruthy();
    expect(optionsFor(0)[0].className).toContain('option-wrong');
    expect(optionsFor(0)[question.answer].className).toContain('option-correct');
    expect(screen.getByText('Answered 1 of ' + QUIZ_SETS[0].questions.length)).toBeTruthy();
  });

  it('locks a question once it has been answered', () => {
    renderWithProviders(<LearnPage />);
    fireEvent.click(optionsFor(0)[QUIZ_SETS[0].questions[0].answer]);
    expect(screen.getByText('Correct.')).toBeTruthy();
    expect(optionsFor(0).every((b) => b.disabled)).toBe(true);
    fireEvent.click(optionsFor(0)[0]);
    expect(screen.getByText('Answered 1 of ' + QUIZ_SETS[0].questions.length)).toBeTruthy();
  });

  it('scores the set once every question is answered and can be retried', () => {
    renderWithProviders(<LearnPage />);
    const set = QUIZ_SETS[0];
    set.questions.forEach((q, i) => fireEvent.click(optionsFor(i)[q.answer]));
    const result = screen.getByText(/You got/);
    expect(within(result.parentElement as HTMLElement).getByText('100%')).toBeTruthy();
    expect(result.textContent).toBe(`You got ${set.questions.length} of ${set.questions.length} correct.`);

    fireEvent.click(screen.getByRole('button', { name: 'Retry this set' }));
    expect(screen.queryByText(/You got/)).toBeNull();
    expect(screen.getByText(`Answered 0 of ${set.questions.length}`)).toBeTruthy();
  });

  it('shows a partial score when some answers are wrong', () => {
    renderWithProviders(<LearnPage />);
    const set = QUIZ_SETS[0];
    set.questions.forEach((q, i) => fireEvent.click(optionsFor(i)[i === 0 ? (q.answer + 1) % 4 : q.answer]));
    expect(screen.getByText(/You got/).textContent).toBe(`You got ${set.questions.length - 1} of ${set.questions.length} correct.`);
  });

  it('switches to another quiz set and starts it fresh', () => {
    renderWithProviders(<LearnPage />);
    fireEvent.click(optionsFor(0)[0]);
    fireEvent.click(screen.getByRole('tab', { name: QUIZ_SETS[1].title }));
    expect(screen.getByRole('tab', { name: QUIZ_SETS[1].title }).getAttribute('aria-selected')).toBe('true');
    expect(screen.getByText(`Answered 0 of ${QUIZ_SETS[1].questions.length}`)).toBeTruthy();
    expect(screen.getByRole('heading', { name: QUIZ_SETS[1].title })).toBeTruthy();
  });
});
