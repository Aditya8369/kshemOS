import { HEADER_TYPOGRAPHY, CARD_SURFACES } from '../../layoutStyles';

/**
 * Standardized Page Header Component.
 * Formats eyebrow labels, page titles, descriptions, and action slots
 * across 'card', 'hero', 'tool', and 'officer' visual variants.
 */
export default function PageHeader({
  eyebrow,
  title,
  description,
  badge,
  actions,
  breadcrumbs,
  onBack,
  backLabel = 'Back',
  variant = 'card', // 'card' | 'hero' | 'tool' | 'officer' | 'unboxed'
  className = '',
  icon: Icon
}) {
  const isHero = variant === 'hero';
  const isOfficer = variant === 'officer';
  const isTool = variant === 'tool';
  const isUnboxed = variant === 'unboxed';

  const titleClass = isHero
    ? HEADER_TYPOGRAPHY.titleHero
    : isOfficer
    ? HEADER_TYPOGRAPHY.titleOfficer
    : isTool
    ? HEADER_TYPOGRAPHY.titleTool
    : HEADER_TYPOGRAPHY.title;

  const descClass = isHero
    ? HEADER_TYPOGRAPHY.descriptionHero
    : isOfficer
    ? HEADER_TYPOGRAPHY.descriptionOfficer
    : isTool
    ? HEADER_TYPOGRAPHY.descriptionTool
    : HEADER_TYPOGRAPHY.description;

  const eyebrowClass = isOfficer
    ? HEADER_TYPOGRAPHY.eyebrowOfficer
    : HEADER_TYPOGRAPHY.eyebrow;

  const containerClasses = isHero
    ? CARD_SURFACES.hero
    : isOfficer
    ? 'space-y-3'
    : isTool
    ? 'space-y-2 mb-6'
    : isUnboxed
    ? 'space-y-3'
    : 'rounded-3xl border border-[var(--paper-line)] bg-white p-6 sm:p-10 shadow-xs relative overflow-hidden space-y-3';

  return (
    <header className={`${containerClasses} ${className}`.trim()}>
      {/* Background ambient blur for card/hero variants */}
      {(variant === 'card' || isHero) && (
        <div
          className="absolute top-0 right-0 w-80 h-80 bg-gradient-to-br from-amber-100/40 via-orange-50/20 to-transparent rounded-full blur-3xl pointer-events-none -mr-20 -mt-20"
          aria-hidden="true"
        />
      )}

      <div className="relative z-10 max-w-3xl space-y-2">
        {/* Optional Back Button & Breadcrumb Navigation */}
        {(onBack || (Array.isArray(breadcrumbs) && breadcrumbs.length > 0)) && (
          <div className="flex flex-wrap items-center gap-3 pb-1">
            {onBack && (
              <button
                type="button"
                onClick={onBack}
                className="inline-flex items-center gap-1.5 min-h-[44px] px-2.5 -ml-2.5 rounded-lg text-sm font-medium text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-black/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--navy)] transition-colors"
                aria-label={backLabel}
              >
                <span aria-hidden="true">&larr;</span>
                <span>{backLabel}</span>
              </button>
            )}
            {Array.isArray(breadcrumbs) && breadcrumbs.length > 0 && (
              <nav aria-label="Breadcrumb">
                <ol className="flex flex-wrap items-center gap-1.5 text-xs sm:text-sm text-[var(--ink-muted)]">
                  {breadcrumbs.map((crumb, idx) => {
                    const isLast = idx === breadcrumbs.length - 1;
                    return (
                      <li key={`${crumb.label}-${idx}`} className="inline-flex items-center gap-1.5">
                        {idx > 0 && <span aria-hidden="true">/</span>}
                        {isLast || !crumb.onClick ? (
                          <span
                            aria-current={isLast ? 'page' : undefined}
                            className={isLast ? 'font-semibold text-[var(--ink)]' : ''}
                          >
                            {crumb.label}
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={crumb.onClick}
                            className="hover:text-[var(--ink)] underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--navy)] rounded"
                          >
                            {crumb.label}
                          </button>
                        )}
                      </li>
                    );
                  })}
                </ol>
              </nav>
            )}
          </div>
        )}

        {/* Eyebrow and Optional Badge */}
        {(eyebrow || badge || Icon) && (
          <div className="flex flex-wrap items-center gap-2">
            {Icon && <Icon className="w-4 h-4 text-[var(--saffron)]" aria-hidden="true" />}
            {eyebrow && <span className={eyebrowClass}>{eyebrow}</span>}
            {badge && <span>{badge}</span>}
          </div>
        )}

        {/* Page Title (Semantic H1) */}
        {title && <h1 className={titleClass}>{title}</h1>}

        {/* Description */}
        {description && (
          <p className={descClass}>
            {description}
          </p>
        )}

        {/* Actions Slot */}
        {actions && (
          <div className="pt-2 flex flex-wrap items-center gap-3">
            {actions}
          </div>
        )}
      </div>
    </header>
  );
}

