import { useState } from 'react';
import {
  ShieldCheck,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  XCircle,
  RotateCcw,
  Trophy,
  Lightbulb,
  AlertTriangle,
  BookOpen
} from 'lucide-react';
import { awarenessQuestions } from '../data/awarenessQuestions';

export default function ScamAwarenessQuiz({ setActiveView }) {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [answers, setAnswers] = useState({});
  const [showResult, setShowResult] = useState(false);

  const question = awarenessQuestions[currentIndex];
  const selectedAnswer = answers[question.id];
  const answered = selectedAnswer !== undefined;
  const correctCount = awarenessQuestions.filter(
    (item) => answers[item.id] === item.answer
  ).length;
  const incorrectQuestions = awarenessQuestions.filter(
    (item) => answers[item.id] !== undefined && answers[item.id] !== item.answer
  );
  const score = Math.round((correctCount / awarenessQuestions.length) * 100);

  function chooseAnswer(optionIndex) {
    if (answered) return;
    setAnswers((previous) => ({
      ...previous,
      [question.id]: optionIndex
    }));
  }

  function restartQuiz() {
    setCurrentIndex(0);
    setAnswers({});
    setShowResult(false);
  }

  const cardClass = "rounded-2xl border border-[var(--paper-line)] bg-white p-5 sm:p-7 shadow-sm";
  const buttonClass = "rounded-xl px-5 py-3 text-sm font-semibold transition-all disabled:cursor-not-allowed";

  if (showResult) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-12 space-y-6">
        <section className={cardClass + " text-center space-y-5"}>
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-amber-100 text-amber-700">
            <Trophy className="h-8 w-8" />
          </div>
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-[var(--saffron)]">
            Assessment completed
          </p>
          <h1 className="font-display text-3xl font-bold text-[var(--ink)] sm:text-4xl">
            Your Cyber Safety Score
          </h1>
          <div className="text-6xl font-bold text-[var(--navy)]">{score}%</div>
          <p className="text-sm text-[var(--ink-text)]">
            You answered {correctCount} out of {awarenessQuestions.length} questions correctly.
          </p>
          <div className="h-3 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-emerald-500 transition-all"
              style={{ width: score + '%' }}
            />
          </div>
          <p className="font-semibold text-[var(--ink)]">
            {score >= 80
              ? 'Excellent! You demonstrate strong cyber safety awareness.'
              : score >= 50
                ? 'Good effort! Review the recommendations to improve your awareness.'
                : 'Keep learning. Reviewing these safety practices can help protect you.'}
          </p>
          <div className="grid grid-cols-2 gap-3 text-left">
            <div className="rounded-xl bg-emerald-50 p-4">
              <CheckCircle2 className="mb-2 h-5 w-5 text-emerald-700" />
              <p className="text-2xl font-bold text-emerald-800">{correctCount}</p>
              <p className="text-xs text-emerald-800">Correct answers</p>
            </div>
            <div className="rounded-xl bg-red-50 p-4">
              <XCircle className="mb-2 h-5 w-5 text-red-700" />
              <p className="text-2xl font-bold text-red-800">{incorrectQuestions.length}</p>
              <p className="text-xs text-red-800">Incorrect answers</p>
            </div>
          </div>
        </section>

        {incorrectQuestions.length > 0 && (
          <section className={cardClass + " space-y-4"}>
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-5 w-5 text-amber-600" />
              <h2 className="text-xl font-bold text-[var(--ink)]">Personalized Safety Recommendations</h2>
            </div>
            <p className="text-sm text-[var(--ink-text)]">
              Review these recommendations for the questions you answered incorrectly.
            </p>
            {incorrectQuestions.map((item) => (
              <div key={item.id} className="rounded-xl border border-amber-200 bg-amber-50 p-4">
                <p className="text-xs font-bold uppercase tracking-wide text-amber-800">{item.category}</p>
                <p className="mt-2 text-sm font-semibold text-[var(--ink)]">{item.question}</p>
                <p className="mt-2 text-sm leading-relaxed text-[var(--ink-text)]">{item.safetyTip}</p>
              </div>
            ))}
          </section>
        )}

        <section className={cardClass + " flex flex-col gap-3 sm:flex-row"}>
          <button onClick={restartQuiz} className={buttonClass + " flex flex-1 items-center justify-center gap-2 bg-[var(--navy)] text-white hover:opacity-90"}>
            <RotateCcw className="h-4 w-4" /> Restart Assessment
          </button>
          {setActiveView && (
            <button onClick={() => setActiveView('awareness')} className={buttonClass + " flex flex-1 items-center justify-center gap-2 border border-[var(--paper-line)] text-[var(--ink)] hover:bg-slate-50"}>
              <BookOpen className="h-4 w-4" /> Explore Awareness Resources
            </button>
          )}
        </section>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-12 space-y-6">
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[var(--navy)] to-[var(--ink)] p-6 text-white sm:p-10">
        <div className="relative z-10 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
            <ShieldCheck className="h-5 w-5" /> CITIZEN CYBER DEFENSE
          </div>
          <h1 className="font-display text-3xl font-bold sm:text-4xl">Scam Awareness Challenge</h1>
          <p className="max-w-2xl text-sm leading-relaxed text-slate-200 sm:text-base">
            Test your ability to recognize common online scams. Learn how to respond safely to suspicious calls, messages, and payment requests.
          </p>
          <div className="flex flex-wrap gap-2 pt-1">
            <span className="rounded-full bg-white/10 px-3 py-1 text-xs">10 Questions</span>
            <span className="rounded-full bg-white/10 px-3 py-1 text-xs">Indian Cyber Fraud Scenarios</span>
            <span className="rounded-full bg-white/10 px-3 py-1 text-xs">Instant Explanations</span>
          </div>
        </div>
      </section>

      <section className={cardClass + " space-y-5"}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs font-bold uppercase tracking-wider text-[var(--saffron)]">
            Question {currentIndex + 1} of {awarenessQuestions.length}
          </span>
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
            {question.category}
          </span>
        </div>

        <div className="h-2 overflow-hidden rounded-full bg-slate-100">
          <div className="h-full rounded-full bg-[var(--saffron)] transition-all" style={{ width: (((currentIndex + 1) / awarenessQuestions.length) * 100) + '%' }} />
        </div>

        <div className="rounded-xl bg-slate-50 p-4 sm:p-5">
          <p className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">Scenario</p>
          <p className="text-sm leading-relaxed text-slate-700">{question.scenario}</p>
        </div>

        <h2 className="text-lg font-bold leading-snug text-[var(--ink)] sm:text-xl">{question.question}</h2>

        <div className="space-y-3">
          {question.options.map((option, index) => {
            const isCorrect = index === question.answer;
            const isSelected = selectedAnswer === index;
            let optionStyle = "border-[var(--paper-line)] hover:border-[var(--navy)] hover:bg-slate-50";
            if (answered && isCorrect) optionStyle = "border-emerald-500 bg-emerald-50 text-emerald-900";
            else if (answered && isSelected) optionStyle = "border-red-500 bg-red-50 text-red-900";

            return (
              <button
                key={option}
                type="button"
                disabled={answered}
                onClick={() => chooseAnswer(index)}
                className={"flex w-full items-start gap-3 rounded-xl border p-4 text-left text-sm transition-all " + optionStyle}
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-bold text-slate-600">
                  {String.fromCharCode(65 + index)}
                </span>
                <span className="flex-1 leading-relaxed">{option}</span>
                {answered && isCorrect && <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />}
                {answered && isSelected && !isCorrect && <XCircle className="h-5 w-5 shrink-0 text-red-600" />}
              </button>
            );
          })}
        </div>

        {answered && (
          <div className={"rounded-xl border p-4 " + (selectedAnswer === question.answer ? "border-emerald-200 bg-emerald-50" : "border-amber-200 bg-amber-50")}>
            <div className="mb-2 flex items-center gap-2 font-bold text-sm text-[var(--ink)]">
              <Lightbulb className="h-5 w-5 text-amber-600" />
              {selectedAnswer === question.answer ? "Correct answer!" : "Learn from this scenario"}
            </div>
            <p className="text-sm leading-relaxed text-[var(--ink-text)]">{question.explanation}</p>
            <p className="mt-3 text-sm font-semibold leading-relaxed text-[var(--ink)]">
              Safety tip: {question.safetyTip}
            </p>
          </div>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-[var(--paper-line)] pt-4">
          <button
            type="button"
            disabled={currentIndex === 0}
            onClick={() => setCurrentIndex((value) => value - 1)}
            className={buttonClass + " flex items-center gap-2 border border-[var(--paper-line)] text-[var(--ink)] hover:bg-slate-50"}
          >
            <ArrowLeft className="h-4 w-4" /> Previous
          </button>
          <button
            type="button"
            disabled={!answered}
            onClick={() => {
              if (currentIndex === awarenessQuestions.length - 1) setShowResult(true);
              else setCurrentIndex((value) => value + 1);
            }}
            className={buttonClass + " flex items-center gap-2 bg-[var(--navy)] text-white hover:opacity-90"}
          >
            {currentIndex === awarenessQuestions.length - 1 ? "View Results" : "Next Question"}
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </section>

      <p className="text-center text-xs text-[var(--ink-text)]/60">
        Your answers stay in this session. No external API or personal information is required.
      </p>
    </main>
  );
}
