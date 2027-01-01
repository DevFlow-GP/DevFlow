import cx from '../../utils/classNames';

/** Checkbox option rendered as a card with title + description. `badge` is a short label such as "Soon". */
export default function CheckboxCard({ checked, onChange, title, description, disabled = false, badge }) {
  return (
    <label className={cx('check-card', disabled && 'is-disabled')}>
      <input
        type="checkbox"
        className="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <div>
        <div className="check-card__title">
          {title}
          {badge && <span className="choice-card__badge">{badge}</span>}
        </div>
        <div className="check-card__description">{description}</div>
      </div>
    </label>
  );
}
