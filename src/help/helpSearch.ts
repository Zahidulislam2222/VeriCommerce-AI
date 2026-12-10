/**
 * Public help: extractive search over the reviewed public pages only.
 * Runs in the browser, sees no account or workspace data, calls no model and never
 * invents text: every answer is a quotation with a link to the page section it came from.
 */
export interface HelpSection { id: string; title: string; body?: string[]; items?: string[] }
export interface HelpPage { path: string; title: string; sections?: HelpSection[] }
export interface HelpSettings { maxResults: number; minScore: number; minCoverage: number; excerptChars: number; stopwords: string[]; synonyms: Record<string, string[]> }
export interface HelpResult { path: string; anchor: string; page: string; section: string; excerpt: string; score: number }

interface Passage { path: string; anchor: string; page: string; section: string; paragraphs: string[]; terms: Map<string, number>; length: number }

const BM25_K1 = 1.2;
const BM25_B = 0.75;

// Longest suffix first; a light, consistent stemmer applied to questions and pages alike.
const SUFFIXES = ['ations', 'ation', 'ments', 'ment', 'ions', 'ion', 'ings', 'ing', 'ness', 'ies', 'ed', 'es', 's', 'e', 'ly'];

export function stem(word: string): string {
  if (word.endsWith('ies') && word.length > 4) return `${word.slice(0, -3)}y`;
  for (const suffix of SUFFIXES) if (word.endsWith(suffix) && word.length - suffix.length >= 3) return word.slice(0, -suffix.length);
  return word;
}

export function terms(text: string, stopwords: ReadonlySet<string>): string[] {
  return text.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, ' ').split(' ')
    .filter((word) => word.length > 1 && !stopwords.has(word)).map(stem);
}

export function buildIndex(pages: HelpPage[], settings: HelpSettings) {
  const stopwords = new Set(settings.stopwords);
  const passages: Passage[] = [];
  for (const page of pages) for (const section of page.sections ?? []) {
    const paragraphs = [...(section.body ?? []), ...(section.items ?? [])];
    const counted = new Map<string, number>();
    const words = terms([page.title, section.title, ...paragraphs].join(' '), stopwords);
    for (const word of words) counted.set(word, (counted.get(word) ?? 0) + 1);
    passages.push({ path: page.path, anchor: section.id, page: page.title, section: section.title, paragraphs, terms: counted, length: words.length });
  }
  const average = passages.reduce((sum, passage) => sum + passage.length, 0) / Math.max(passages.length, 1);
  const frequency = new Map<string, number>();
  for (const passage of passages) for (const word of passage.terms.keys()) frequency.set(word, (frequency.get(word) ?? 0) + 1);
  const synonyms = new Map(Object.entries(settings.synonyms).map(([word, list]) => [stem(word), list.map(stem)]));
  return { passages, average, frequency, stopwords, synonyms };
}

export function ask(index: ReturnType<typeof buildIndex>, question: string, settings: HelpSettings): HelpResult[] {
  const wanted = [...new Set(terms(question, index.stopwords))];
  if (!wanted.length) return [];
  // A question term matches its own stem or any maintained synonym of it.
  const variants = new Map(wanted.map((word) => [word, [word, ...(index.synonyms.get(word) ?? [])]]));
  const total = index.passages.length;
  const idf = (word: string) => { const documents = index.frequency.get(word) ?? 0; return Math.log(1 + (total - documents + 0.5) / (documents + 0.5)); };
  const scored = index.passages.map((passage) => {
    let score = 0; let matched = 0;
    for (const word of wanted) {
      const options = variants.get(word) ?? [word];
      const match = options.find((option) => passage.terms.has(option));
      if (!match) continue;
      const count = passage.terms.get(match) ?? 0;
      matched += 1;
      score += idf(match) * (count * (BM25_K1 + 1)) / (count + BM25_K1 * (1 - BM25_B + BM25_B * passage.length / index.average));
    }
    // Most question words must appear: lower recall, but unrelated questions are not answered.
    return { passage, score, coverage: matched / wanted.length };
  }).filter((item) => item.score >= settings.minScore && item.coverage >= settings.minCoverage)
    .sort((a, b) => b.score - a.score || a.passage.path.localeCompare(b.passage.path));
  return scored.slice(0, settings.maxResults).map(({ passage, score }) => {
    const accepted = new Set([...variants.values()].flat());
    const best = passage.paragraphs.map((text) => ({ text, hits: terms(text, index.stopwords).filter((word) => accepted.has(word)).length }))
      .sort((a, b) => b.hits - a.hits)[0]?.text ?? '';
    const excerpt = best.length > settings.excerptChars ? `${best.slice(0, settings.excerptChars).replace(/\s+\S*$/, '')}…` : best;
    return { path: passage.path, anchor: passage.anchor, page: passage.page, section: passage.section, excerpt, score };
  });
}
