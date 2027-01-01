// A page's own title, sentence and share picture. Next replaces openGraph and twitter whole, so each page gives all of both.
export function pageMeta(title, description, picture) {
  const images = [{url: '/share/' + picture + '.jpg', width: 1200, height: 630, alt: title}];
  return {
    title, description,
    openGraph: {type: 'website', siteName: 'Petroglyf', title, description, images},
    twitter: {card: 'summary_large_image', title, description, images}
  };
}
