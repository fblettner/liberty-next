// i18next 27 types `t()` strictly by default (`strictInterpolationChecks`: a string with variables needs its
// options at every call). Our keys are plain strings — the locales are not declared as i18next's resources, so the
// keys and their variables cannot be checked anyway — and many helpers take `t` as a plain
// `(key, options) => string`: the behaviour of i18next 26 is kept.
import 'i18next'

declare module 'i18next' {
  interface CustomTypeOptions {
    strictInterpolationChecks: false
  }
}
