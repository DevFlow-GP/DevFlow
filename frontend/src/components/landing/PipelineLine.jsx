import { useState } from 'react';
import cx from '../../utils/classNames';

/**
 * The hero: the logo's cloud, with its arrow carried through every stage of the
 * real pipeline (JTE user_apps template) to the live URL. Selecting a stage says
 * what it does and what makes it stop the build.
 */
export default function PipelineLine({ source, target, stages, initialStage }) {
  const [open, setOpen] = useState(initialStage);
  const [touched, setTouched] = useState(false);

  const select = (name) => {
    setOpen(name);
    setTouched(true);
  };

  return (
    <div className="flowline">
      <svg className="flowline__cloud" viewBox="130 195 570 355" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="flowline-cloud" gradientUnits="userSpaceOnUse" x1="130" y1="0" x2="700" y2="0">
            <stop offset="0" style={{ stopColor: 'var(--flow-start)' }} />
            <stop offset="1" style={{ stopColor: 'var(--flow-leave)' }} />
          </linearGradient>
        </defs>
        <path
          className="flowline__outline"
          pathLength="1"
          d="M622 488A103 103 0 0 0 541 318A130 130 0 0 0 288 317H250A108.5 108.5 0 0 0 250 534H700"
          stroke="url(#flowline-cloud)"
          strokeWidth="26.6"
        />
        <path className="flowline__prompt" d="M300 381L350 417L300 457M386 454H460" strokeWidth="22" />
      </svg>
      <span className="flowline__source">{source}</span>

      <div className="flowline__track" aria-hidden="true" />
      <svg className="flowline__head flowline__head--right" viewBox="0 0 30 46" fill="none" aria-hidden="true">
        <path d="M7 7L23 23L7 39" stroke="currentColor" strokeWidth="14" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <svg className="flowline__head flowline__head--down" viewBox="0 0 46 30" fill="none" aria-hidden="true">
        <path d="M7 7L23 23L39 7" stroke="currentColor" strokeWidth="14" strokeLinecap="round" strokeLinejoin="round" />
      </svg>

      <ol className={cx('flowline__stages', touched && 'is-touched')}>
        {stages.map((stage, index) => {
          const isOpen = stage.name === open;
          const detailId = `stage-detail-${index}`;
          return (
            <li key={stage.name} className="station" style={{ '--i': index }}>
              <button
                type="button"
                className="station__button"
                aria-expanded={isOpen}
                aria-controls={isOpen ? detailId : undefined}
                onClick={() => select(stage.name)}
              >
                <span className="station__dot" aria-hidden="true" />
                {stage.name}
              </button>
              {isOpen && (
                <div className="station__detail" id={detailId}>
                  <p className="station__does">{stage.does}</p>
                  <p className="station__stops">{stage.stops}</p>
                </div>
              )}
            </li>
          );
        })}
      </ol>
      <div className="flowline__target">{target}</div>
    </div>
  );
}
