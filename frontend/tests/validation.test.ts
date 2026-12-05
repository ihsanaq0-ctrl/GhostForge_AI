import { loginSchema, campaignSchema, payloadSchema, createCaseSchema, validate } from '@/lib/validation';

describe('Validation Schemas', () => {
  describe('loginSchema', () => {
    it('accepts valid login data', () => {
      const result = loginSchema.safeParse({ email: 'test@example.com', password: 'supersecret123' });
      expect(result.success).toBe(true);
    });

    it('rejects invalid email', () => {
      const result = loginSchema.safeParse({ email: 'not-an-email', password: 'supersecret123' });
      expect(result.success).toBe(false);
    });

    it('rejects password shorter than 8 characters', () => {
      const result = loginSchema.safeParse({ email: 'test@example.com', password: 'short' });
      expect(result.success).toBe(false);
      const sevenChars = loginSchema.safeParse({ email: 'test@example.com', password: '1234567' });
      expect(sevenChars.success).toBe(false);
    });
  });

  describe('createCaseSchema', () => {
    it('accepts valid case data', () => {
      const result = createCaseSchema.safeParse({ title: 'Suspicious Activity', severity: 'high' });
      expect(result.success).toBe(true);
    });

    it('rejects short title', () => {
      const result = createCaseSchema.safeParse({ title: 'AB', severity: 'medium' });
      expect(result.success).toBe(false);
    });

    it('rejects invalid severity', () => {
      const result = createCaseSchema.safeParse({ title: 'Test', severity: 'extreme' });
      expect(result.success).toBe(false);
    });
  });

  describe('campaignSchema', () => {
    it('accepts valid campaign', () => {
      const result = campaignSchema.safeParse({ target: '10.0.1.0/24', phases: ['recon', 'scanning'] });
      expect(result.success).toBe(true);
    });

    it('rejects empty target', () => {
      const result = campaignSchema.safeParse({ target: '', phases: ['recon'] });
      expect(result.success).toBe(false);
    });

    it('rejects empty phases', () => {
      const result = campaignSchema.safeParse({ target: '10.0.1.0/24', phases: [] });
      expect(result.success).toBe(false);
    });
  });

  describe('payloadSchema', () => {
    it('accepts valid payload config', () => {
      const result = payloadSchema.safeParse({ format: 'powershell', lhost: '192.168.1.100', lport: 4444, target_os: 'windows' });
      expect(result.success).toBe(true);
    });

    it('rejects invalid port', () => {
      const result = payloadSchema.safeParse({ format: 'exe', lhost: '10.0.0.1', lport: 99999, target_os: 'windows' });
      expect(result.success).toBe(false);
    });
  });

  describe('validate helper', () => {
    it('returns success with data on valid input', () => {
      const result = validate(loginSchema, { email: 'a@b.com', password: '12345678' });
      expect(result.success).toBe(true);
      if (result.success) {
        expect(result.data.email).toBe('a@b.com');
      }
    });

    it('returns errors on invalid input', () => {
      const result = validate(loginSchema, { email: 'bad', password: 'short' });
      expect(result.success).toBe(false);
      if (!result.success) {
        expect(result.errors.email).toBeDefined();
        expect(result.errors.password).toBeDefined();
      }
    });
  });
});
