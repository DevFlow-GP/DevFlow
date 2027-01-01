/** What the pipeline looks for, and what makes it stop a build. */
export default function ChecksSection({ id, title, description, items }) {
  return (
    <section className="landing-section" id={id}>
      <div className="landing__inner landing-split">
        <div>
          <h2 className="landing-section__title">{title}</h2>
          <p className="landing-section__text">{description}</p>
        </div>
        <dl className="checks">
          {items.map((item) => (
            <div key={item.title} className="check">
              <dt>{item.title}</dt>
              <dd>{item.description}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
