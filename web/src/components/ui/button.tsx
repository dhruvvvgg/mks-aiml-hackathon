import * as React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/lib/utils';

/**
 * Apple's four button styles. A button is at least 36 px high (44 on a phone); the small size is 32 px with a 40 px hit area from a pseudo-element, so two buttons never overlap.
 *   prominent    filled with the tint: the one primary action of an area.
 *   bordered     a control surface with a hairline: the default.
 *   plain        text in the tint, a fill on hover: the quiet action.
 *   destructive  bordered with the risk colour: removes or resets something.
 * `default`, `outline` and `ghost` are the older names for prominent, bordered and plain.
 */
const buttonVariants = cva(
  'inline-flex shrink-0 items-center justify-center gap-1.5 rounded-control text-callout font-medium whitespace-nowrap pressable focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus disabled:pointer-events-none disabled:opacity-40 [&_svg]:size-4 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        prominent: 'bg-history text-on-history hover:bg-[color-mix(in_srgb,var(--history)_88%,var(--ink))] active:bg-[color-mix(in_srgb,var(--history)_80%,var(--ink))]',
        bordered: 'bg-control text-ink ring-1 ring-inset ring-rule-strong hover:bg-fill-3 active:bg-fill-2',
        plain: 'text-tint hover:bg-fill-3 active:bg-fill-2',
        destructive: 'bg-control text-risk ring-1 ring-inset ring-rule-strong hover:bg-fill-3 active:bg-fill-2',
        default: 'bg-history text-on-history hover:bg-[color-mix(in_srgb,var(--history)_88%,var(--ink))] active:bg-[color-mix(in_srgb,var(--history)_80%,var(--ink))]',
        outline: 'bg-control text-ink ring-1 ring-inset ring-rule-strong hover:bg-fill-3 active:bg-fill-2',
        ghost: 'text-ink-2 hover:bg-fill-3 hover:text-ink active:bg-fill-2',
      },
      size: {
        default: 'min-h-9 px-4 max-lg:min-h-11',
        sm: 'relative min-h-8 px-3 after:absolute after:-inset-y-1 after:inset-x-0 after:content-[\'\'] max-lg:min-h-11 max-lg:after:inset-y-0',
        icon: 'size-9 max-lg:size-11',
      },
    },
    defaultVariants: { variant: 'bordered', size: 'default' },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : 'button';
    return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
  },
);
Button.displayName = 'Button';

export { buttonVariants };
