/**
 * Shared constants for the GhostForge AI frontend.
 */

export const APP_NAME = 'GhostForge AI';
export const APP_VERSION = '1.0.0';

// ---------------------------------------------------------------------------
// Badge colour mapping
// The Badge component accepts: 'default' | 'error' | 'warning' | 'success' | 'info'
// ---------------------------------------------------------------------------

/** Maps an alert/case/approval severity string to a Badge variant. */
export const SEVERITY_COLORS: Record<string, 'error' | 'warning' | 'info' | 'default'> = {
  critical: 'error',
  high: 'error',
  medium: 'warning',
  low: 'info',
  info: 'info',
};

/** Maps a status string to a Badge variant. */
export const STATUS_COLORS: Record<string, 'error' | 'warning' | 'success' | 'info' | 'default'> = {
  open: 'warning',
  new: 'info',
  active: 'info',
  enriched: 'success',
  false_positive: 'default',
  retired: 'default',
  investigating: 'info',
  escalated: 'warning',
  dismissed: 'default',
  contained: 'warning',
  pending: 'warning',
  resolved: 'success',
  completed: 'success',
  closed: 'success',
  approved: 'success',
  denied: 'error',
  failed: 'error',
  expired: 'default',
  cancelled: 'default',
  idle: 'success',
};

// ---------------------------------------------------------------------------
// Shared types
// ---------------------------------------------------------------------------

/** Union of all Badge visual variants. */
export type BadgeVariant = 'default' | 'error' | 'warning' | 'success' | 'info';
