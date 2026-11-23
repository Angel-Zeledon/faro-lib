/**
 * The long form of the training site's lessons (learning.stockai.es): the
 * explanation, worked examples, use cases, common mistakes, exercises and the
 * scenario questions of each lesson. One file per lesson and language
 * (./es/<key>.ts …), loaded on demand by ./index.ts, so opening one lesson does
 * not download the other thirty-two.
 *
 * Same rule as learningQuiz.ts: every statement is what the app does today,
 * checked against the code. When a screen, a label or a rule changes, the
 * lesson that names it changes too. Figures in examples must add up.
 *
 * In every string `**bold**` marks the exact label of a button, field or menu.
 */
import type { QuizKey, QuizQuestion } from '../learningQuiz'

export interface LessonSection {
  title: string
  /** Paragraphs. */
  body: string[]
  /** Numbered steps, when the section says how to do something. */
  steps?: string[]
  /** Something worth doing. */
  tip?: string
  /** Something that goes wrong if ignored. */
  warn?: string
}

export interface LessonExample {
  title: string
  /** The numbers the example starts from. */
  situation: string
  table?: { head: string[]; rows: string[][] }
  /** The working, one step per line. */
  steps: string[]
  result: string
}

export interface LessonCase {
  title: string
  /** The kind of business ("Ferretería, 2 bodegas"). Always invented. */
  business: string
  situation: string
  /** What they do in StockAI, screen by screen. */
  steps: string[]
  outcome: string
}

/** Scenario questions: exactly this many per lesson, so the home page can say
 *  how long a test is without downloading it. */
export const DEPTH_QUESTIONS = 6
export type ScenarioQuestions = [
  QuizQuestion, QuizQuestion, QuizQuestion, QuizQuestion, QuizQuestion, QuizQuestion,
]

export interface LessonDepth {
  /** Reading time, in minutes. */
  minutes: number
  /** "At the end you will be able to…" */
  goals: string[]
  sections: LessonSection[]
  examples: LessonExample[]
  cases: LessonCase[]
  mistakes: { wrong: string; instead: string }[]
  /** Exercises to do in the app, with the way to know it came out right. */
  tryIt: { task: string; check: string }[]
  faq: { q: string; a: string }[]
  /** Appended to the lesson's own practice questions. First option = right. */
  questions: ScenarioQuestions
}

export interface LearningExtras {
  /** `{n}`. */
  readTime: string
  tocTitle: string
  essentials: string
  goalsTitle: string
  sectionsTitle: string
  examplesTitle: string
  exampleWord: string
  exampleResult: string
  casesTitle: string
  caseDo: string
  caseOutcome: string
  mistakesTitle: string
  mistakeWrong: string
  mistakeInstead: string
  tryTitle: string
  tryLead: string
  tryCheck: string
  faqTitle: string
  tip: string
  warn: string
  loadingLesson: string
  loadFailed: string
  retry: string
  practiceTitle: string
  /** `{n}`. */
  practiceLead: string
  navCases: string
  navGlossary: string
  pathsTitle: string
  pathsLead: string
  paths: { role: string; who: string; keys: QuizKey[] }[]
  casesPageTitle: string
  casesPageLead: string
  casesAll: string
  openLesson: string
  glossaryTitle: string
  glossaryLead: string
  glossarySearch: string
  glossaryEmpty: string
}
