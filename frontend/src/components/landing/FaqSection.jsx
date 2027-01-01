import Icon from '../ui/Icon';

function FaqItem({ question, answer }) {
  return (
    <details className="faq-item">
      <summary className="faq-item__summary">
        <span>{question}</span>
        <Icon name="expand_more" className="faq-item__chevron" />
      </summary>
      <p className="faq-item__answer">{answer}</p>
    </details>
  );
}

export default function FaqSection({ id, title, items }) {
  return (
    <section className="landing-section" id={id}>
      <div className="landing__inner landing-split">
        <h2 className="landing-section__title">{title}</h2>
        <div>
          {items.map((item) => (
            <FaqItem key={item.id} {...item} />
          ))}
        </div>
      </div>
    </section>
  );
}
