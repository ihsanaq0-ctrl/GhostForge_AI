# GhostForge AI - Frontend

Enterprise-grade Next.js frontend for the GhostForge AI purple-team cybersecurity platform.

## 🚀 Quick Start

### Prerequisites

- Node.js 18+ or later
- npm 9.0.0 or later

### Installation

```bash
# Install dependencies
npm install

# Copy environment variables
cp .env.example .env.local

# Update NEXT_PUBLIC_API_BASE_URL if backend is on different host
# Default: http://localhost:8000
```

### Development

```bash
# Start development server
npm run dev

# Open http://localhost:3000 in your browser
```

### Building

```bash
# Build for production
npm run build

# Start production server
npm start

# Run type checking
npm run type-check

# Run linting
npm run lint

# Run tests
npm test
```

## 📁 Project Structure

```
frontend/
├── app/                    # Next.js app directory
│   ├── layout.tsx         # Root layout
│   ├── page.tsx           # Landing page
│   └── not-found.tsx      # 404 page
├── components/             # React components
│   ├── Button.tsx         # Button component
│   ├── Card.tsx           # Card component
│   ├── Badge.tsx          # Badge component
│   ├── Header.tsx         # Header layout
│   └── Footer.tsx         # Footer layout
├── lib/                   # Utility functions
│   ├── api.ts            # API client
│   ├── constants.ts      # Constants
│   └── types.ts          # TypeScript types
├── styles/                # Global styles
│   ├── globals.css       # Global styles
│   └── variables.css     # CSS variables
├── public/                # Static assets
├── __tests__/             # Test files
└── [config files]         # Configuration files
```

## 🎨 Design System

### Colors

The platform uses a cybersecurity-themed color palette with GhostForge purple as the primary:

- **Primary**: `#9d5cff` - GhostForge Purple
- **Success**: `#22c55e` - Cyber Green
- **Warning**: `#f59e0b` - Amber
- **Error**: `#ef4444` - Cyber Red
- **Neutral**: Gradients of dark grey

### Typography

- **Font Family**: System fonts (-apple-system, Segoe UI, etc.)
- **Mono**: Fira Code, Courier New
- **Scale**: 8-level scale from xs (0.75rem) to 4xl (2.25rem)

### Components

#### Button

```tsx
import Button from '@/components/Button';

<Button variant="primary" size="md">
  Click me
</Button>
```

Variants: `primary`, `secondary`, `outline`, `danger`
Sizes: `sm`, `md`, `lg`

#### Card

```tsx
import Card, { CardHeader, CardContent, CardFooter } from '@/components/Card';

<Card>
  <CardHeader>Title</CardHeader>
  <CardContent>Content</CardContent>
  <CardFooter>Footer</CardFooter>
</Card>
```

#### Badge

```tsx
import Badge from '@/components/Badge';

<Badge variant="success">Active</Badge>
```

Variants: `success`, `warning`, `error`, `info`, `default`

## 🔌 API Integration

The frontend includes a type-safe API client:

```tsx
import { apiClient } from '@/lib/api';
import { API_ENDPOINTS } from '@/lib/constants';

const response = await apiClient.get(API_ENDPOINTS.HEALTH);
```

### Environment Variables

- `NEXT_PUBLIC_API_BASE_URL` - Backend API endpoint (default: http://localhost:8000)
- `NEXT_PUBLIC_APP_VERSION` - Application version
- `NEXT_PUBLIC_APP_NAME` - Application name

## 🧪 Testing

```bash
# Run tests
npm test

# Run tests in watch mode
npm test:watch
```

## 🐳 Docker

Build and run with Docker:

```bash
# Build image
docker build -t ghostforge-frontend:latest .

# Run container
docker run -p 3000:3000 \
  -e NEXT_PUBLIC_API_BASE_URL=http://api:8000 \
  ghostforge-frontend:latest
```

## 📚 Development Workflow

### Adding a New Component

1. Create component in `components/`
2. Export with TypeScript types
3. Use Tailwind CSS for styling
4. Follow naming conventions (PascalCase for components)

### Code Standards

- **TypeScript**: Strict mode enabled
- **Linting**: ESLint with Next.js config
- **Formatting**: Tailwind CSS class ordering
- **Accessibility**: WCAG AA compliance
- **Performance**: Optimized Next.js 14+ patterns

### Responsive Design

The application is mobile-first with breakpoints:

- `sm`: 640px
- `md`: 768px
- `lg`: 1024px
- `xl`: 1280px
- `2xl`: 1536px

## 🛡️ Security

- Security headers configured in `next.config.js`
- No secrets in source code (use `.env.local`)
- API error handling with proper status codes
- CORS ready for backend integration

## 🔍 Performance

- Image optimization enabled
- Automatic code splitting
- CSS-in-JS with Tailwind
- Type checking in build
- Strict mode for development

## 📖 Resources

- [Next.js Documentation](https://nextjs.org/docs)
- [TypeScript Handbook](https://www.typescriptlang.org/docs/)
- [Tailwind CSS](https://tailwindcss.com/docs)
- [React Documentation](https://react.dev)

## 📝 License

Proprietary - GhostForge AI

## 🤝 Support

For issues and questions:
- Email: support@ghostforge.ai
- Documentation: Visit `/docs`
