import { ArticleLink, AssignmentBlockRenderer, AudioBlockRenderer, CaseStudy, Checklist, FurtherReading, KeyTakeaways, KnowledgeCheck, MaterialBlock, QuizBlock, Reflection, ResourceLink, Summary, TryThis, VideoBlock } from './LearningBlocks'

// Block type -> renderer for lesson content (passed to ArticleContent's
// `extraRenderers`). Keys match backend content_blocks.LEARNING_BLOCK_SANITIZERS.
export const LEARNING_RENDERERS = {
  keyTakeaways: KeyTakeaways,
  tryThis: TryThis,
  reflection: Reflection,
  caseStudy: CaseStudy,
  checklist: Checklist,
  knowledgeCheck: KnowledgeCheck,
  resourceLink: ResourceLink,
  furtherReading: FurtherReading,
  summary: Summary,
  articleLink: ArticleLink,
  video: VideoBlock,
  material: MaterialBlock,
  audio: AudioBlockRenderer,
  quiz: QuizBlock,
  assignment: AssignmentBlockRenderer,
}
