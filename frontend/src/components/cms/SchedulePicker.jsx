import DatePicker from 'react-datepicker'
import 'react-datepicker/dist/react-datepicker.css'

// Loaded only when an editor opens the scheduler (React.lazy in
// ArticleWorkflowPanel), so react-datepicker and date-fns stay out of the
// article editor's initial chunk.
export default function SchedulePicker(props) {
  return <DatePicker {...props} />
}
