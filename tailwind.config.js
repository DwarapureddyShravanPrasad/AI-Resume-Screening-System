/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: ['./templates/**/*.html'],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Space Grotesk"', 'sans-serif'],
        sans: ['Inter', 'sans-serif'],
      },
      colors: {
        primary: '#2563EB',
        secondary: '#4F46E5',
        accent: '#06B6D4',
        success: '#10B981',
        danger: '#EF4444',
        warning: '#F59E0B',
        surface: '#F8FAFC',
        darkbg: '#0F172A',
      },
      boxShadow: {
        glow: '0 0 40px rgba(37, 99, 235, 0.25)',
      },
    },
  },
  safelist: [
    'bg-emerald-50', 'text-emerald-700', 'border-emerald-200',
    'dark:bg-emerald-900/30', 'dark:text-emerald-300', 'dark:border-emerald-800',
    'bg-red-50', 'text-red-700', 'border-red-200',
    'dark:bg-red-900/30', 'dark:text-red-300', 'dark:border-red-800',
    'bg-amber-50', 'text-amber-700', 'border-amber-200',
    'dark:bg-amber-900/30', 'dark:text-amber-300', 'dark:border-amber-800',
    'bg-blue-50', 'text-blue-700', 'border-blue-200',
    'dark:bg-blue-900/30', 'dark:text-blue-300', 'dark:border-blue-800',
    'text-success', 'text-warning', 'text-danger', 'text-primary', 'text-accent', 'text-secondary',
    'bg-success', 'bg-warning', 'bg-danger', 'bg-primary', 'bg-accent', 'bg-secondary',
    'bg-success/10', 'bg-warning/10', 'bg-danger/10', 'bg-primary/10', 'bg-accent/10', 'bg-secondary/10',
  ],
  plugins: [],
}
