import { createContext } from 'react'

// The current course's uploaded materials, provided by the Studio program
// editor so a lesson's "Learning material" block can offer them.
// Value: { programId, materials: [{id, title, fileFormat, fileSize}], reload }
export const LearningMaterialsContext = createContext(null)
