import { useId } from 'react';
import cx from '../../utils/classNames';

/** The DevFlow mark (a cloud whose bottom stroke is an arrow, around a prompt) and name. */
export default function Logo({ className }) {
  const gradient = useId();
  return (
    <span className={cx('logo', className)}>
      <svg className="logo__mark" viewBox="118 180 574 420" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id={gradient} gradientUnits="userSpaceOnUse" x1="122" y1="0" x2="687" y2="0">
            <stop offset="0" style={{ stopColor: 'var(--flow-start)' }} />
            <stop offset="0.6" style={{ stopColor: 'var(--flow-mid)' }} />
            <stop offset="1" style={{ stopColor: 'var(--flow-end)' }} />
          </linearGradient>
        </defs>
        <g stroke={`url(#${gradient})`} strokeWidth="50">
          <path d="M622 488A103 103 0 0 0 541 318A130 130 0 0 0 288 317H250A108.5 108.5 0 0 0 250 534H575" />
          <path d="M530 482L582 531L530 578" />
        </g>
        <path d="M292 381L347 417L292 461M380 454H464" style={{ stroke: 'var(--color-on-surface)' }} strokeWidth="30" />
      </svg>
      <span>
        Dev<span className="logo__flow">Flow</span>
      </span>
    </span>
  );
}
