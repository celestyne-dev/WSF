// Shared by the Studio course editor and the partner course editor (Batch D3b).
export const PROGRAM_TYPES = [
  { value: 'course', label: 'Course' },
  { value: 'masterclass', label: 'Masterclass' },
  { value: 'program', label: 'Program' },
  { value: 'learning_series', label: 'Learning Series' },
  { value: 'challenge', label: 'Challenge' },
]

export const DELIVERY_MODES = [
  { value: 'self_paced', label: 'Self-paced' },
  { value: 'live_online', label: 'Live online' },
  { value: 'in_person', label: 'In person' },
  { value: 'hybrid', label: 'Hybrid' },
]

export const DIFFICULTY_LEVELS = ['beginner', 'intermediate', 'advanced', 'all_levels']

export const AUDIENCE_TYPES = ['aspiring_leaders', 'professionals', 'entrepreneurs', 'founders', 'career_changers', 'students', 'general']

export const DURATION_UNITS = ['minutes', 'hours', 'days', 'weeks']

export const LIMITS = { learningOutcomes: 12, outcomeLength: 300, skills: 12, skillLength: 60, title: 200, subtitle: 300 }

export const inputClass = 'w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'
