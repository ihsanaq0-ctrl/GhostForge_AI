import React from 'react';

interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  elevated?: boolean;
}

const Card = React.forwardRef<HTMLDivElement, CardProps>(
  ({ elevated = true, className, children, ...props }, ref) => {
    const baseStyles =
      'rounded-xl bg-white dark:bg-dark-card text-cyberdark-900 dark:text-dark-primary overflow-hidden transition-all duration-200';

    const elevatedStyles = elevated
      ? 'shadow-md hover:shadow-lg dark:border dark:border-dark-muted'
      : 'border border-cyberdark-200 dark:border-dark-muted';

    const combinedClassName = `${baseStyles} ${elevatedStyles} ${className || ''}`;

    return (
      <div ref={ref} className={combinedClassName} {...props}>
        {children}
      </div>
    );
  }
);

Card.displayName = 'Card';

interface CardHeaderProps extends React.HTMLAttributes<HTMLDivElement> {}

const CardHeader = React.forwardRef<HTMLDivElement, CardHeaderProps>(
  ({ className, children, ...props }, ref) => (
    <div
      ref={ref}
      className={`border-b border-cyberdark-200 dark:border-dark-muted px-6 py-4 ${className || ''}`}
      {...props}
    >
      {children}
    </div>
  )
);

CardHeader.displayName = 'CardHeader';

interface CardContentProps extends React.HTMLAttributes<HTMLDivElement> {}

const CardContent = React.forwardRef<HTMLDivElement, CardContentProps>(
  ({ className, children, ...props }, ref) => (
    <div ref={ref} className={`px-6 py-4 ${className || ''}`} {...props}>
      {children}
    </div>
  )
);

CardContent.displayName = 'CardContent';

interface CardFooterProps extends React.HTMLAttributes<HTMLDivElement> {}

const CardFooter = React.forwardRef<HTMLDivElement, CardFooterProps>(
  ({ className, children, ...props }, ref) => (
    <div
      ref={ref}
      className={`border-t border-cyberdark-200 dark:border-dark-muted px-6 py-4 ${className || ''}`}
      {...props}
    >
      {children}
    </div>
  )
);

CardFooter.displayName = 'CardFooter';

export default Card;
export { CardHeader, CardContent, CardFooter };
