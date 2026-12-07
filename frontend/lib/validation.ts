/**
 * Zod validation schemas for the GhostForge AI frontend.
 *
 * Used by forms (login, campaign, payload, case creation) and their tests.
 */

import { z } from 'zod';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

export const loginSchema = z.object({
  email: z.string().email('Invalid email address'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
});

export const createCaseSchema = z.object({
  title: z.string().min(3, 'Title must be at least 3 characters'),
  severity: z.enum(['low', 'medium', 'high', 'critical'], {
    error: 'Severity must be low, medium, high, or critical',
  }),
});

export const campaignSchema = z.object({
  target: z.string().min(1, 'Target is required'),
  phases: z.array(z.string()).nonempty('At least one phase is required'),
});

export const payloadSchema = z.object({
  format: z.string().min(1, 'Format is required'),
  lhost: z.string().min(1, 'LHOST is required'),
  lport: z.number().int().min(1).max(65535, 'Port must be 1-65535'),
  target_os: z.string().min(1, 'Target OS is required'),
});

// ---------------------------------------------------------------------------
// Validation helper
// ---------------------------------------------------------------------------

type ValidationResultSuccess<T> = { success: true; data: T };
type ValidationResultFailure = { success: false; errors: Record<string, string> };
type ValidationResult<T> = ValidationResultSuccess<T> | ValidationResultFailure;

/**
 * Validate data against a Zod schema and return a unified result shape.
 *
 * On success:  { success: true,  data: T }
 * On failure:  { success: false, errors: { fieldName: "message", ... } }
 */
export function validate<T>(
  schema: z.ZodType<T>,
  data: unknown,
): ValidationResult<T> {
  const result = schema.safeParse(data);
  if (result.success) {
    return { success: true, data: result.data };
  }

  const errors: Record<string, string> = {};
  for (const issue of result.error.issues) {
    // Use the first field in the path or a fallback
    const field = issue.path.length > 0 ? String(issue.path[0]) : '_root';
    if (!errors[field]) {
      errors[field] = issue.message;
    }
  }
  return { success: false, errors };
}
