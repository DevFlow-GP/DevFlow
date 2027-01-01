export default function HowItWorksSection({ id, title, steps, note }) {
  return (
    <section className="landing-section landing-section--tint" id={id}>
      <div className="landing__inner">
        <h2 className="landing-section__title">{title}</h2>
        <ol className="how-steps">
          {steps.map((step, index) => (
            <li key={step.title}>
              <h3 className="how-step__title">
                <span className="how-step__number">{index + 1}</span>
                {step.title}
              </h3>
              <p className="how-step__text">{step.description}</p>
            </li>
          ))}
        </ol>
        <p className="how-note">
          <strong>{note.title}</strong> {note.text}
        </p>
      </div>
    </section>
  );
}
