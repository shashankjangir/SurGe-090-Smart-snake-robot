import { cloneElement, isValidElement, type ButtonHTMLAttributes, type ReactElement } from 'react';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  asChild?: boolean;
}

export function Button({ asChild, className = '', children, ...props }: ButtonProps) {
  const base =
    'inline-flex items-center justify-center rounded-xl bg-white px-4 py-2 text-sm font-semibold text-black transition-colors hover:bg-neutral-200 ' +
    className;
  if (asChild && isValidElement(children)) {
    const child = children as ReactElement<{ className?: string }>;
    return cloneElement(child, { className: `${base} ${child.props.className ?? ''}` });
  }
  return (
    <button className={base} {...props}>
      {children}
    </button>
  );
}
