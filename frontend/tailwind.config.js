/** Semantic tokens only. Components never reference raw hex. @see docs/DESIGN.md */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: ['class', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        canvas: 'rgb(var(--canvas) / <alpha-value>)',
        surface: 'rgb(var(--surface) / <alpha-value>)',
        'surface-2': 'rgb(var(--surface-2) / <alpha-value>)',
        border: 'rgb(var(--border) / <alpha-value>)',
        'border-strong': 'rgb(var(--border-strong) / <alpha-value>)',
        ink: 'rgb(var(--ink) / <alpha-value>)',
        'ink-2': 'rgb(var(--ink-2) / <alpha-value>)',
        'ink-3': 'rgb(var(--ink-3) / <alpha-value>)',
        accent: 'rgb(var(--accent) / <alpha-value>)',
        'risk-low': 'rgb(var(--risk-low) / <alpha-value>)',
        'risk-medium': 'rgb(var(--risk-medium) / <alpha-value>)',
        'risk-high': 'rgb(var(--risk-high) / <alpha-value>)',
        'risk-critical': 'rgb(var(--risk-critical) / <alpha-value>)',
      },
      fontFamily: {
        sans: ['ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      fontSize: {
        '2xs': ['0.6875rem', { lineHeight: '1rem' }],
        xs: ['0.75rem', { lineHeight: '1.125rem' }],
        sm: ['0.875rem', { lineHeight: '1.375rem' }],
        base: ['1rem', { lineHeight: '1.5rem' }],
        lg: ['1.25rem', { lineHeight: '1.75rem' }],
        xl: ['1.5rem', { lineHeight: '2rem' }],
        '2xl': ['1.875rem', { lineHeight: '2.25rem' }],
        '3xl': ['2.375rem', { lineHeight: '2.75rem' }],
        /* Display sizes. Marketing surfaces only -- an analyst console has no
           business setting type this large. Tracking tightens as size grows,
           which is what stops big type looking like enlarged body text. */
        '4xl': ['3rem', { lineHeight: '1.1', letterSpacing: '-0.02em' }],
        '5xl': ['3.75rem', { lineHeight: '1.05', letterSpacing: '-0.028em' }],
        '6xl': ['4.75rem', { lineHeight: '1.0', letterSpacing: '-0.034em' }],
        '7xl': ['6rem', { lineHeight: '0.96', letterSpacing: '-0.04em' }],
      },
      boxShadow: {
        /* Elevation as a short, deliberate scale. Shadows are tinted with the
           canvas colour rather than pure black, so they read as depth in dark
           mode instead of a smudge. */
        e1: '0 1px 2px rgb(var(--shadow) / 0.06), 0 1px 1px rgb(var(--shadow) / 0.04)',
        e2: '0 2px 4px rgb(var(--shadow) / 0.07), 0 4px 12px rgb(var(--shadow) / 0.06)',
        e3: '0 8px 24px rgb(var(--shadow) / 0.12), 0 2px 6px rgb(var(--shadow) / 0.08)',
        e4: '0 24px 56px rgb(var(--shadow) / 0.20), 0 8px 16px rgb(var(--shadow) / 0.10)',
      },
      borderRadius: { DEFAULT: '4px', card: '8px' },
      transitionDuration: {
        fast: '120ms', panel: '200ms', slow: '420ms', reveal: '700ms',
      },
      transitionTimingFunction: {
        /* 'out' for things arriving, 'spring' for things the user caused.
           Nothing here overshoots much: this is a banking tool, not a toy. */
        out: 'cubic-bezier(0.16, 1, 0.3, 1)',
        spring: 'cubic-bezier(0.34, 1.26, 0.64, 1)',
      },
      keyframes: {
        rise: {
          from: { opacity: '0', transform: 'translate3d(0, 14px, 0)' },
          to: { opacity: '1', transform: 'none' },
        },
        sheen: {
          from: { backgroundPosition: '200% 0' },
          to: { backgroundPosition: '-200% 0' },
        },
      },
      animation: {
        rise: 'rise 600ms cubic-bezier(0.16, 1, 0.3, 1) both',
        sheen: 'sheen 1.6s linear infinite',
      },
    },
  },
  plugins: [],
}
