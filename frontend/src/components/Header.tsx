interface HeaderProps {
  total: number
  completed: number
}

function Header({ total, completed }: HeaderProps) {
  return (
    <header>
      <h1>My Todo List</h1>

      <p>Total: {total}</p>
      <p>Completed: {completed}</p>
      <p>Pending: {total - completed}</p>
    </header>
  )
}

export default Header