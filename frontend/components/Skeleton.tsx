import React from 'react';

interface SkeletonProps {
  className?: string;
  variant?: 'text' | 'card' | 'circle' | 'chart';
  width?: string;
  height?: string;
}

const Skeleton = ({ className = '', variant = 'text', width, height }: SkeletonProps) => {
  const base = 'animate-pulse bg-cyberdark-200 rounded';

  const variants: Record<string, string> = {
    text: 'h-4 w-full',
    card: 'h-32 w-full rounded-xl',
    circle: 'h-10 w-10 rounded-full',
    chart: 'h-48 w-full rounded-lg',
  };

  const style: React.CSSProperties = {};
  if (width) style.width = width;
  if (height) style.height = height;

  return (
    <div
      className={`${base} ${variants[variant] || variants.text} ${className}`}
      style={style}
    />
  );
};

// ====== Pre-built skeleton layouts ======

export const PageSkeleton = ({ cards = 4 }: { cards?: number }) => (
  <div className="container py-8 space-y-6">
    <div className="space-y-2">
      <Skeleton variant="text" width="200px" height="28px" />
      <Skeleton variant="text" width="320px" height="16px" />
    </div>
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: cards }).map((_, i) => (
        <Skeleton key={i} variant="card" />
      ))}
    </div>
    <Skeleton variant="chart" />
    <Skeleton variant="card" />
  </div>
);

export const TableSkeleton = ({ rows = 5 }: { rows?: number }) => (
  <div className="space-y-3">
    <Skeleton variant="text" width="100%" height="40px" />
    {Array.from({ length: rows }).map((_, i) => (
      <Skeleton key={i} variant="text" width="100%" height="32px" />
    ))}
  </div>
);

export const StatCardSkeleton = () => (
  <div className="rounded-xl bg-white p-6 shadow-md space-y-3">
    <Skeleton variant="text" width="80px" height="14px" />
    <Skeleton variant="text" width="60px" height="32px" />
  </div>
);

export default Skeleton;
