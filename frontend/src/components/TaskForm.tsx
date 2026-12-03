
import { useState } from 'react'
import type { FormEvent } from 'react'

interface TaskFormProps {
  onAdd: (title: string) => void
}

function TaskForm({ onAdd }: TaskFormProps) {
  const [title, setTitle] = useState('')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const trimmedTitle = title.trim()

    if (!trimmedTitle) {
      return
    }

    onAdd(trimmedTitle)
    setTitle('')
  }

  return (
    <form onSubmit={handleSubmit}>
      <input
        value={title}
        placeholder="Enter a new task"
        onChange={event => setTitle(event.target.value)}
      />

      <button type="submit">
        Add Task
      </button>
    </form>
  )
}

export default TaskForm
