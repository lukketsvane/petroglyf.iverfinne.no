export const TITLE = 'Petroglyf: a library of rock carvings and paintings';
export const SITE = 'https://petroglyf.iverfinne.no';
export const MAKER = 'Iver Finne';
export const REPO = 'https://github.com/lukketsvane/petroglyf.iverfinne.no';
// An address anybody can write to. While it is empty the pages offer only the public list of mistakes on GitHub.
export const CONTACT = '';

// Where a mistake or a wish for removal goes, with the drawing or page already filled in.
export function reportUrl(subject, question = 'What is wrong, and how do you know?') {
  const title = encodeURIComponent(subject), body = encodeURIComponent(question + '\n\n');
  return CONTACT ? `mailto:${CONTACT}?subject=${title}&body=${body}` : `${REPO}/issues/new?title=${title}&body=${body}`;
}
