import cx from '../../utils/classNames';

/** Radio option rendered as a selectable card. `badge` is a short label such as "Soon". */
export default function ChoiceCard({ name, value, checked, onChange, title, description, disabled = false, badge }) {
  return (
    <label className={cx('choice-card', checked && 'is-selected', disabled && 'is-disabled')}>
      <input
        type="radio"
        className="visually-hidden"
        name={name}
        value={value}
        checked={checked}
        disabled={disabled}
        onChange={() => onChange(value)}
      />
      <span className="choice-card__title">
        {title}
        {badge && <span className="choice-card__badge">{badge}</span>}
      </span>
      <span className="choice-card__description">{description}</span>
    </label>
  );
}
