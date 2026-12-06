// Batch D3b: the course editor's server calls, swappable so the partner
// portal can reuse the Studio curriculum editor, materials section and media
// picker against its own organization-scoped endpoints. The default is the
// Studio API, so every existing editor behaves exactly as before.
import { createContext, useContext } from 'react'
import {
  deleteLearningMaterial,
  fetchAdminLearningProgram,
  fetchLearningMaterials,
  renameLearningMaterial,
  updateAdminLearningCurriculum,
  uploadLearningMaterial,
} from '../../api/learning'
import { fetchMediaLibrary, uploadMedia } from '../../api/media'

export const STUDIO_EDITOR_API = {
  partner: false,
  fetchProgram: fetchAdminLearningProgram,
  saveCurriculum: updateAdminLearningCurriculum,
  fetchMaterials: fetchLearningMaterials,
  uploadMaterial: uploadLearningMaterial,
  renameMaterial: renameLearningMaterial,
  deleteMaterial: deleteLearningMaterial,
  fetchMedia: fetchMediaLibrary,
  uploadMedia,
}

export const LearningEditorApiContext = createContext(STUDIO_EDITOR_API)

export function useLearningEditorApi() {
  return useContext(LearningEditorApiContext)
}
