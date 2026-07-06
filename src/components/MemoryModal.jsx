import { useEffect, useState } from 'react'
import { X, Brain, Trash2, Edit2, Check, XCircle } from 'lucide-react'
import { api } from '../services/api'

/**
 * MemoryModal — View and manage long-term memory for the user.
 */
const MemoryModal = ({ isOpen, onClose }) => {
  const [memories, setMemories] = useState([])
  const [loading, setLoading] = useState(true)
  const [editingId, setEditingId] = useState(null)
  const [editContent, setEditContent] = useState('')
  const [editCategory, setEditCategory] = useState('')

  // Close on Escape
  useEffect(() => {
    if (!isOpen) return
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isOpen, onClose])

  // Fetch memories
  useEffect(() => {
    if (!isOpen) return

    let isMounted = true

    const fetchMemories = async () => {
      // Small delay to avoid synchronous state update in effect
      await Promise.resolve()

      if (isMounted) setLoading(true)
      try {
        const data = await api.get('/memories')
        if (isMounted) setMemories(data)
      } catch (err) {
        console.error('Failed to load memories:', err)
      } finally {
        if (isMounted) setLoading(false)
      }
    }

    fetchMemories()

    return () => {
      isMounted = false
    }
  }, [isOpen])

  const handleDelete = async (id) => {
    try {
      await api.delete(`/memories/${id}`)
      setMemories((prev) => prev.filter((m) => m.id !== id))
    } catch (err) {
      console.error('Failed to delete memory:', err)
    }
  }

  const startEdit = (mem) => {
    setEditingId(mem.id)
    setEditContent(mem.content)
    setEditCategory(mem.category)
  }

  const cancelEdit = () => {
    setEditingId(null)
    setEditContent('')
    setEditCategory('')
  }

  const saveEdit = async (mem) => {
    try {
      const updated = await api.put(`/memories/${mem.id}`, {
        content: editContent,
        category: editCategory,
        importance_score: mem.importance_score,
      })
      setMemories((prev) => prev.map((m) => (m.id === updated.id ? updated : m)))
      setEditingId(null)
    } catch (err) {
      console.error('Failed to update memory:', err)
    }
  }

  if (!isOpen) return null

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-sidebar-bg border border-border-app rounded-xl w-full max-w-2xl shadow-2xl flex flex-col max-h-[90vh] animate-fade-in"
        role="dialog"
        aria-modal="true"
        aria-labelledby="memory-title"
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-border-app flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2">
            <Brain size={18} className="text-purple-400" />
            <h3 id="memory-title" className="text-sm font-semibold text-primary">
              Long-Term Memory
            </h3>
          </div>
          <button
            onClick={onClose}
            className="text-neutral-400 hover:text-primary p-1.5 rounded-lg hover:bg-card-bg transition-colors"
            aria-label="Close memory panel"
          >
            <X size={16} />
          </button>
        </div>

        {/* Scrollable body */}
        <div className="overflow-y-auto flex-1 scrollbar-thin scrollbar-thumb-neutral-800 scrollbar-track-transparent">
          <div className="p-6 space-y-6 text-xs select-none">
            {loading ? (
              <p className="text-neutral-500 font-mono text-center py-4">Loading memories...</p>
            ) : memories.length === 0 ? (
              <p className="text-neutral-500 font-mono text-center py-4">
                No memories stored yet. I will learn as we chat.
              </p>
            ) : (
              <div className="space-y-4">
                {memories.map((mem) => (
                  <div
                    key={mem.id}
                    className="p-4 bg-card-bg border border-border-app rounded-xl group relative transition-colors hover:border-purple-500/30"
                  >
                    {editingId === mem.id ? (
                      <div className="space-y-3">
                        <div>
                          <label className="text-[10px] text-neutral-500 uppercase tracking-widest mb-1 block">
                            Category
                          </label>
                          <select
                            value={editCategory}
                            onChange={(e) => setEditCategory(e.target.value)}
                            className="bg-sidebar-bg border border-border-app rounded p-1.5 text-primary outline-none"
                          >
                            {['Preference', 'Project', 'Goal', 'Personal', 'Work', 'Fact'].map(
                              (cat) => (
                                <option key={cat} value={cat}>
                                  {cat}
                                </option>
                              )
                            )}
                          </select>
                        </div>
                        <div>
                          <label className="text-[10px] text-neutral-500 uppercase tracking-widest mb-1 block">
                            Content
                          </label>
                          <textarea
                            value={editContent}
                            onChange={(e) => setEditContent(e.target.value)}
                            className="w-full bg-sidebar-bg border border-border-app rounded p-2 text-primary outline-none min-h-[60px]"
                          />
                        </div>
                        <div className="flex justify-end gap-2 mt-2">
                          <button
                            onClick={cancelEdit}
                            className="p-1.5 rounded-md hover:bg-neutral-800 text-neutral-400 hover:text-red-400"
                          >
                            <XCircle size={14} />
                          </button>
                          <button
                            onClick={() => saveEdit(mem)}
                            className="p-1.5 rounded-md hover:bg-neutral-800 text-neutral-400 hover:text-green-400"
                          >
                            <Check size={14} />
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-start justify-between">
                        <div className="flex-1 pr-4">
                          <span className="text-[9px] font-semibold uppercase tracking-wider font-mono text-purple-400 bg-purple-500/10 px-1.5 py-0.5 rounded-md mb-2 inline-block">
                            {mem.category}
                          </span>
                          <p className="text-primary text-[13px] leading-relaxed select-text">
                            {mem.content}
                          </p>
                        </div>
                        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                          <button
                            onClick={() => startEdit(mem)}
                            className="p-1.5 rounded-md hover:bg-neutral-800 text-neutral-500 hover:text-blue-400 transition-colors"
                            title="Edit Memory"
                          >
                            <Edit2 size={13} />
                          </button>
                          <button
                            onClick={() => handleDelete(mem.id)}
                            className="p-1.5 rounded-md hover:bg-neutral-800 text-neutral-500 hover:text-red-400 transition-colors"
                            title="Delete Memory"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Footer */}
        <div className="px-5 py-3 border-t border-border-app bg-sidebar-bg flex justify-end shrink-0">
          <button
            onClick={onClose}
            className="bg-purple-600 hover:bg-purple-500 text-white font-medium px-4 py-1.5 rounded text-xs transition-colors cursor-pointer"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  )
}

export default MemoryModal
