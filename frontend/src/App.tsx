
import { useState } from 'react'

import Header from './components/Header'
import TaskForm from './components/TaskForm'
import TaskList from './components/TaskList'
import type { Task } from './types/task'

function App() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [nextId, setNextId] = useState(1)

  function addTask(title: string) {
    const newTask: Task = {
      id: nextId,
      title: title,
      completed: false,
    }

    setTasks(prev => [...prev, newTask])
    setNextId(prev => prev + 1)
  }

  function deleteTask(id: number) {
    setTasks(prev =>
      prev.filter(task => task.id !== id)
    )
  }

  function toggleTask(id: number) {
    setTasks(prev =>
      prev.map(task =>
        task.id === id
          ? {
              ...task,
              completed: !task.completed,
            }
          : task
      )
    )
  }

  const completedCount = tasks.filter(
    task => task.completed
  ).length

  return (
    <main>
      <Header
        total={tasks.length}
        completed={completedCount}
      />

      <TaskForm onAdd={addTask} />

      <TaskList
        tasks={tasks}
        onDelete={deleteTask}
        onToggle={toggleTask}
      />
    </main>
  )
}

export default App
