/** Link to a deployed app, shown without "https://". Opens in a new tab. */
export default function LiveUrl({ url }) {
  // Table rows are clickable too: don't let them react to this link.
  const stop = (event) => event.stopPropagation();
  return (
    <a href={url} target="_blank" rel="noreferrer" className="text-link" onClick={stop} onKeyDown={stop}>
      {url.replace(/^https?:\/\//, '')}
    </a>
  );
}
