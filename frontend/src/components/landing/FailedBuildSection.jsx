import StageLine from '../ui/StageLine';

/** An example failed build, drawn with the same line and log colors as the build page. */
export default function FailedBuildSection({ id, title, description, stages, log, caption }) {
  return (
    <section className="landing-section landing-section--tint" id={id}>
      <div className="landing__inner">
        <h2 className="landing-section__title">{title}</h2>
        <p className="landing-section__text">{description}</p>
        <figure className="failure-example">
          <StageLine stages={stages} pendingLabel="Not reached" />
          <div className="failure-example__log">
            {log.map((line) => (
              <div key={line.text} className={`log-line log-line--${line.tone}`}>
                {line.text}
              </div>
            ))}
          </div>
          <figcaption className="failure-example__caption">{caption}</figcaption>
        </figure>
      </div>
    </section>
  );
}
