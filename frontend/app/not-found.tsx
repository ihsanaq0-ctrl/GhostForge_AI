import { Metadata } from 'next';
import Card, { CardContent } from '@/components/Card';

export const metadata: Metadata = {
  title: 'Not Found - GhostForge AI',
  description: 'Page not found',
};

export default function NotFound() {
  return (
    <div className="container flex flex-col items-center justify-center py-24">
      <Card className="max-w-md text-center">
        <CardContent className="space-y-6 py-12">
          <div className="text-6xl">404</div>
          <div className="space-y-2">
            <h1 className="text-2xl font-bold text-cyberdark-900">
              Page Not Found
            </h1>
            <p className="text-cyberdark-600">
              The page you're looking for doesn't exist or has been moved.
            </p>
          </div>
          <a
            href="/"
            className="inline-block rounded-lg bg-ghostforge-500 px-6 py-2 font-medium text-white transition-colors duration-200 hover:bg-ghostforge-600"
          >
            Back to Home
          </a>
        </CardContent>
      </Card>
    </div>
  );
}
