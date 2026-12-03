
import type { Task } from '../types/task'

interface TaskItemProps {
  task: Task
  onDelete: (id: number) => void
  onToggle: (id: number) => void
}

function TaskItem({
  task,
  onDelete,
  onToggle,
}: TaskItemProps) {
  return (
    <li>
      <input
        type="checkbox"
        checked={task.completed}
        onChange={() => onToggle(task.id)}
      />

      <span
        style={{
          textDecoration: task.completed
            ? 'line-through'
            : 'none',
        }}
      >
        {task.title}
      </span>

      <button onClick={() => onDelete(task.id)}>
        Delete
      </button>
    </li>
  )
}

export default TaskItem
