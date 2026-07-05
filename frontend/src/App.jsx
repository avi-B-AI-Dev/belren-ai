import { useState, useRef, useEffect } from 'react'
import './App.css'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

const BACKEND_URL = 'http://localhost:8000'
const BRAND_NAME = 'BELREN'   // ← add this line


function App() {
  const [project, setProject] = useState('recipes')
  const [availableProjects, setAvailableProjects] = useState([])
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [sessionId, setSessionId] = useState(null)
  const [chats, setChats] = useState([])
  const [documentsOnly, setDocumentsOnly] = useState(false)
  const [webSearch, setWebSearch] = useState(true)
  const [showCreateModal, setShowCreateModal] = useState(false)
  const [newProjectName, setNewProjectName] = useState('')
  const [newProjectDescription, setNewProjectDescription] = useState('')
  const [selectedFiles, setSelectedFiles] = useState([])
  const [creatingProject, setCreatingProject] = useState(false)
  const [createError, setCreateError] = useState(null)
  const [expandedProjects, setExpandedProjects] = useState({})
  const [showUploadModal, setShowUploadModal] = useState(false)
  const [uploadTargetProject, setUploadTargetProject] = useState('')
  const [uploadFiles, setUploadFiles] = useState([])
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState(null)
  const [uploadResult, setUploadResult] = useState(null)
  const [chatAttachedFiles, setChatAttachedFiles] = useState([])
  const [attachingFile, setAttachingFile] = useState(false)
    
  const messagesEndRef = useRef(null)
  const textareaRef = useRef(null)
  const chatFileInputRef = useRef(null)
  
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  // Auto-resize the textarea as the user types
  useEffect(() => {
    const ta = textareaRef.current
    if (!ta) return
    const MAX_HEIGHT = 200
  
    ta.style.height = 'auto'
    const desiredHeight = Math.min(ta.scrollHeight, MAX_HEIGHT)
    ta.style.height = `${desiredHeight}px`
    ta.style.overflowY = ta.scrollHeight > MAX_HEIGHT ? 'auto' : 'hidden'
    }, [input])

  // Fetch chat list on app mount
  useEffect(() => {
    loadChatList()
    }, [])

  useEffect(() => {
    loadProjects()
    }, [])

  useEffect(() => {
      if (!sessionId) return
      // Find which project the current chat belongs to
      const activeChat = chats.find(c => c.session_id === sessionId)
      if (activeChat) {
        setExpandedProjects(prev => ({
          ...prev,
          [activeChat.project]: true,
        }))
      }
    }, [sessionId, chats])
  
  const handleNewChat = () => {
    setMessages([])
    setSessionId(null)
    setInput('')
  }

  const closeCreateModal = () => {
    if (creatingProject) return  // don't allow closing mid-creation
    setShowCreateModal(false)
    setNewProjectName('')
    setNewProjectDescription('')
    setSelectedFiles([])
    setCreateError(null)
  }

  const openUploadModal = (projectName) => {
    setUploadTargetProject(projectName)
    setUploadFiles([])
    setUploadError(null)
    setUploadResult(null)
    setShowUploadModal(true)
  }
  
  const closeUploadModal = () => {
    if (uploading) return
    setShowUploadModal(false)
    setUploadTargetProject('')
    setUploadFiles([])
    setUploadError(null)
    setUploadResult(null)
  }

  const loadChatList = async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/chats`)
      if (!response.ok) return
      const data = await response.json()
      setChats(data.chats)
    } catch (error) {
      console.error('Failed to load chat list:', error)
    }
  }

  const loadChat = async (id) => {
    try {
      const response = await fetch(`${BACKEND_URL}/chats/${id}`)
      if (!response.ok) return
      const data = await response.json()
      setSessionId(data.session_id)
      setMessages(data.messages)
      setInput('')
      // Switch to the chat's project so new messages are in the right scope
      if (data.project) setProject(data.project)
    } catch (error) {
      console.error('Failed to load chat:', error)
    }
  }

  const deleteChat = async (id, event) => {
    // Stop the click from bubbling up to the parent button (which would load the chat)
    event.stopPropagation()
    
    if (!confirm('Delete this chat?')) return
    
    try {
      await fetch(`${BACKEND_URL}/chats/${id}`, {
        method: 'DELETE',
      })
      // If we deleted the chat we were viewing, clear the right panel
      if (id === sessionId) {
        handleNewChat()
      }
      loadChatList()
    } catch (error) {
      console.error('Failed to delete chat:', error)
    }
  }

  const loadProjects = async () => {
    try {
      const response = await fetch(`${BACKEND_URL}/projects`)
      if (!response.ok) return
      const data = await response.json()
      setAvailableProjects(data.projects)
    } catch (error) {
      console.error('Failed to load projects:', error)
    }
  }

  const toggleProject = (name) => {
    setExpandedProjects(prev => ({
      ...prev,
      [name]: !prev[name],
    }))
  }


  const selectProject = (name) => {
    setProject(name)
    // Expand the project when clicking it
    setExpandedProjects(prev => ({ ...prev, [name]: true }))
    // Start a fresh chat in this project
    handleNewChat()
  }
  const handleCreateProject = async () => {
    setCreatingProject(true)
    setCreateError(null)
    
    try {
      const formData = new FormData()
      formData.append('name', newProjectName.trim())
      formData.append('description', newProjectDescription.trim())
      
      for (const file of selectedFiles) {
        formData.append('files', file)
      }
      
      const response = await fetch(`${BACKEND_URL}/projects`, {
        method: 'POST',
        body: formData,
      })
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}))
        throw new Error(errorData.detail || `Server error: ${response.status}`)
      }
      
      const data = await response.json()
      
      // Refresh project list and switch to the new project
      await loadProjects()
      setProject(data.project.name)
      handleNewChat()
      closeCreateModal()
    } catch (error) {
      console.error('Failed to create project:', error)
      setCreateError(error.message || 'Failed to create project')
    } finally {
      setCreatingProject(false)
    }
  }

  const handleDeleteProject = async (name, event) => {
    event.stopPropagation()
    
    if (!confirm(`Delete project "${name}" and all its chats? This cannot be undone.`)) return
    
    try {
      const response = await fetch(`${BACKEND_URL}/projects/${name}`, {
        method: 'DELETE',
      })
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}))
        throw new Error(errorData.detail || `Server error: ${response.status}`)
      }
      
      // Refresh both projects and chats
      await loadProjects()
      await loadChatList()
      
      // If the user was on the deleted project, switch to another one
      if (project === name) {
        // Find first remaining project
        const remaining = availableProjects.filter(p => p.name !== name)
        if (remaining.length > 0) {
          setProject(remaining[0].name)
        } else {
          setProject('')  // no projects left
        }
        handleNewChat()
      }
    } catch (error) {
      console.error('Failed to delete project:', error)
      alert(`Failed to delete: ${error.message}`)
    }
  }


  const handleUploadFiles = async () => {
    if (uploadFiles.length === 0) return
    
    setUploading(true)
    setUploadError(null)
    setUploadResult(null)
    
    try {
      const formData = new FormData()
      for (const file of uploadFiles) {
        formData.append('files', file)
      }
      
      const response = await fetch(`${BACKEND_URL}/projects/${uploadTargetProject}/upload`, {
        method: 'POST',
        body: formData,
      })
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}))
        throw new Error(errorData.detail || `Server error: ${response.status}`)
      }
      
      const data = await response.json()
      setUploadResult(data)
      
      // Refresh project list (chunk count updates)
      await loadProjects()
    } catch (error) {
      console.error('Failed to upload files:', error)
      setUploadError(error.message || 'Failed to upload files')
    } finally {
      setUploading(false)
    }
  }


  const handleSend = async () => {
    const question = input.trim()
    if (!question || isLoading) return
    
    // 1. Immediately add the user message
    setMessages(prev => [...prev, { role: 'user', content: question }])
    setInput('')
    setIsLoading(true)
    
    // 2. Add an empty assistant message that we'll fill in as chunks arrive
    setMessages(prev => [...prev, { role: 'assistant', content: '', sources: [] }])
    
    try {
      const response = await fetch(`${BACKEND_URL}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project: project,
          question: question,
          session_id: sessionId,
          documents_only: documentsOnly,
          web_search: webSearch,
        }),
      })
      
      if (!response.ok) {
        throw new Error(`Server error: ${response.status}`)
      }
      
      // 3. Read the stream chunk by chunk
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        
        // Decode the bytes and append to our buffer
        buffer += decoder.decode(value, { stream: true })
        
        // Process complete events (separated by \n\n)
        const lines = buffer.split('\n\n')
        buffer = lines.pop() || ''   // keep any incomplete event for the next iteration
        
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          
          const jsonStr = line.slice(6)   // strip "data: "
          let event
          try {
            event = JSON.parse(jsonStr)
          } catch {
            continue
          }
          
          // 4. Handle each event type
          if (event.type === 'session_id') {
            if (!sessionId) setSessionId(event.session_id)
          } else if (event.type === 'chunk') {
            // Append the text piece to the last (assistant) message
            setMessages(prev => {
              const updated = [...prev]
              const last = updated[updated.length - 1]
              updated[updated.length - 1] = { 
                ...last, 
                content: last.content + event.text 
              }
              return updated
            })
              // Refresh sidebar to show the new chat / updated title
              loadChatList()
          } else if (event.type === 'done') {
            // Attach sources to the last message
            setMessages(prev => {
              const updated = [...prev]
              const last = updated[updated.length - 1]
              updated[updated.length - 1] = { 
                ...last, 
                sources: event.sources 
              }
              return updated
            })
          } else if (event.type === 'error') {
            setMessages(prev => {
              const updated = [...prev]
              const last = updated[updated.length - 1]
              updated[updated.length - 1] = { 
                ...last, 
                content: `⚠️ Error: ${event.message}`,
                isError: true,
              }
              return updated
            })
          }
        }
      }
    } catch (error) {
      console.error('Chat error:', error)
      setMessages(prev => {
        const updated = [...prev]
        const last = updated[updated.length - 1]
        updated[updated.length - 1] = { 
          ...last, 
          content: `⚠️ Error: ${error.message}. Make sure the backend is running at ${BACKEND_URL}.`,
          isError: true,
        }
        return updated
      })
    } finally {
      setIsLoading(false)
    }
  }
  
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }
  
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="sidebar-header">
          <button className="sidebar-new-chat" onClick={handleNewChat}>
          + New Chat
          </button>
          <button 
              className="sidebar-new-project" 
              onClick={() => setShowCreateModal(true)}
          >
          + New Project
          </button>
        </div>
  
              <div className="sidebar-projects">
                {availableProjects.length === 0 ? (
                  <p className="sidebar-empty">No projects yet</p>
                ) : (
                  availableProjects.map(proj => {
                    const projectChats = chats.filter(c => c.project === proj.name)
                    const isExpanded = !!expandedProjects[proj.name]
                    const isActive = project === proj.name
                    
                    return (
                      <div key={proj.name} className="project-group">
                        <div 
                          className={`project-row ${isActive ? 'active' : ''}`}
                        >
                          <button 
                            className="project-toggle"
                            onClick={() => toggleProject(proj.name)}
                            title={isExpanded ? 'Collapse' : 'Expand'}
                          >
                            {isExpanded ? '▼' : '▶'}
                          </button>
                          <button 
                            className="project-name"
                            onClick={() => selectProject(proj.name)}
                            title={proj.description || proj.name}
                          >
                            {proj.name}
                            <span className="project-meta">{proj.chunk_count}</span>
                          </button>
                          <button
                            className="project-upload"
                            onClick={(e) => {
                              e.stopPropagation()
                              openUploadModal(proj.name)
                            }}
                            title="Upload files to this project"
                          >
                            ↑
                          </button>
                          <button
                            className="project-delete"
                            onClick={(e) => handleDeleteProject(proj.name, e)}
                            title="Delete project"
                          >
                            ×
                          </button>
                        </div>
                        
                        {isExpanded && (
                          <div className="project-chats">
                            {projectChats.length === 0 ? (
                              <p className="project-empty">No chats</p>
                            ) : (
                              projectChats.map(chat => (
                                <div
                                  key={chat.session_id}
                                  className={`sidebar-chat-item ${chat.session_id === sessionId ? 'active' : ''}`}
                                  onClick={() => loadChat(chat.session_id)}
                                >
                                  <div className="sidebar-chat-title">{chat.title}</div>
                                  <button
                                    className="sidebar-chat-delete"
                                    onClick={(e) => deleteChat(chat.session_id, e)}
                                    title="Delete chat"
                                  >
                                    ×
                                  </button>
                                </div>
                              ))
                            )}
                          </div>
                        )}
                      </div>
                    )
                  })
                )}
              </div>
            </aside>
      
      <div className="main-area">
        <header className="app-header">
          <div className="app-brand">
            <h1 className="app-title">{BRAND_NAME} AI</h1>
          </div>
          
          <div className="header-controls">
            <span className="current-project-label">
              Project: <strong>{project}</strong>
            </span>
          </div>
        </header>
        
        <main className="app-main">
          <div className="messages">
            {messages.length === 0 && (
              <div className="empty-state">
                <p>Ask {BRAND_NAME} AI a question to get started.</p>
              </div>
            )}
            
            {messages.map((msg, i) => (
              <div key={i} className={`message message-${msg.role}`}>
                <div className={`message-bubble ${msg.isError ? 'message-error' : ''}`}>
                  {msg.role === 'assistant' ? (
                    msg.content ? (
                      <div className="markdown-content">
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>
                          {msg.content}
                        </ReactMarkdown>
                      </div>
                    ) : (
                      <div className="thinking-dots">
                        <span className="dot"></span>
                        <span className="dot"></span>
                        <span className="dot"></span>
                      </div>
                    )
                  ) : (
                    msg.content
                  )}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="message-sources">
                      <span className="sources-label">📎 Sources:</span>
                      <div className="sources-chips">
                        {msg.sources.map((src, idx) => (
                          <span key={idx} className="source-chip" title={src}>
                            {src}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))}
            
            <div ref={messagesEndRef} />
          </div>
          
          <div className="input-container">
            <div className="toggle-bar">
              <label className="toggle">
              <input
              type="checkbox"
              checked={documentsOnly}
              onChange={(e) => setDocumentsOnly(e.target.checked)}
              />
              <span>Documents only</span>
              </label>
    
              <label className="toggle">
              <input
                type="checkbox"
                checked={webSearch}
                onChange={(e) => setWebSearch(e.target.checked)}
                disabled={documentsOnly}
              />
              <span>Web search</span>
              </label>
            </div>
  
          <div className="input-area">
           <textarea
           ref={textareaRef}
           className="input-box"
           value={input}
           onChange={(e) => setInput(e.target.value)}
           onKeyDown={handleKeyDown}
           placeholder= {`Ask ${BRAND_NAME} AI anything...`}
            rows={1}
            disabled={isLoading}
            />
            <button 
              className="send-button" 
              onClick={handleSend}
              disabled={!input.trim() || isLoading}
              >
              Send
              </button>
            </div>
          </div>
        </main>
      </div>
      {showCreateModal && (
        <div className="modal-overlay" onClick={closeCreateModal}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>Create New Project</h2>
              <button className="modal-close" onClick={closeCreateModal}>×</button>
            </div>
            
            <div className="modal-body">
              <div className="form-field">
                <label>Name</label>
                <input
                  type="text"
                  placeholder="e.g. sales-docs"
                  value={newProjectName}
                  onChange={(e) => setNewProjectName(e.target.value)}
                />
                <p className="field-hint">Letters, numbers, dashes, underscores only</p>
              </div>
        
              <div className="form-field">
                <label>Description (optional)</label>
                <textarea
                    placeholder="What's in this project?"
                    value={newProjectDescription}
                    onChange={(e) => setNewProjectDescription(e.target.value)}
                    rows={2}
                  />
              </div>
        
                <div className="form-field">
                  <label>Files</label>
                  <input
                    type="file"
                    multiple
                    accept=".txt,.md,.pdf,.docx,.pptx,.xlsx"
                    onChange={(e) => setSelectedFiles(Array.from(e.target.files))}
                  />
                  
                  {selectedFiles.length > 0 ? (
                    <ul className="file-list">
                      {selectedFiles.map((f, idx) => (
                        <li key={idx}>
                          {f.name} <span className="file-size">({Math.round(f.size / 1024)} KB)</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="field-hint">No files selected</p>
                  )}
                  <p className="field-hint">.txt, .md, .pdf, .docx, .pptx, .xlsx (max 50MB each)</p>
                </div>
                {createError && (
                <div className="form-error">
                  ⚠️ {createError}
                </div>
                )}
              </div>
              
              <div className="modal-footer">
                <button 
                  className="btn-secondary" 
                  onClick={closeCreateModal}
                  disabled={creatingProject}
                >
                  Cancel
                </button>
                <button 
                  className="btn-primary" 
                  onClick={handleCreateProject}
                  disabled={!newProjectName.trim() || creatingProject}
                >
                  {creatingProject ? 'Creating...' : 'Create'}
                </button>
                 
              </div>
            </div>
          </div>
        )}
        {showUploadModal && (
            <div className="modal-overlay" onClick={closeUploadModal}>
              <div className="modal" onClick={(e) => e.stopPropagation()}>
                <div className="modal-header">
                  <h2>Upload to {uploadTargetProject}</h2>
                  <button className="modal-close" onClick={closeUploadModal}>×</button>
                </div>
                
                <div className="modal-body">
                  {!uploadResult ? (
                    <>
                      <div className="form-field">
                        <label>Files</label>
                        <input
                          type="file"
                          multiple
                          accept=".txt,.md,.pdf,.docx,.pptx,.xlsx"
                          onChange={(e) => setUploadFiles(Array.from(e.target.files))}
                        />
                        
                        {uploadFiles.length > 0 ? (
                          <ul className="file-list">
                            {uploadFiles.map((f, idx) => (
                              <li key={idx}>
                                {f.name} <span className="file-size">({Math.round(f.size / 1024)} KB)</span>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="field-hint">No files selected</p>
                        )}
                        <p className="field-hint">.txt, .md, .pdf, .docx, .pptx, .xlsx (max 50MB each)</p>
                      </div>
                      
                      {uploadError && (
                        <div className="form-error">
                          ⚠️ {uploadError}
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="upload-result">
                      <p><strong>✓ Upload complete</strong></p>
                      <p>{uploadResult.files_saved} file{uploadResult.files_saved !== 1 ? 's' : ''} saved, {uploadResult.chunks_added} chunk{uploadResult.chunks_added !== 1 ? 's' : ''} added.</p>
                      
                      {uploadResult.renames.length > 0 && (
                        <div className="upload-renames">
                          <p><strong>Renamed (conflict):</strong></p>
                          <ul>
                            {uploadResult.renames.map((r, idx) => (
                              <li key={idx}>{r.original} → {r.saved_as}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                      
                      {uploadResult.failed_files.length > 0 && (
                        <div className="upload-failures">
                          <p><strong>Failed:</strong></p>
                          <ul>
                            {uploadResult.failed_files.map((f, idx) => (
                              <li key={idx}>{f.file}: {f.error}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  )}
                </div>
                
                <div className="modal-footer">
                  {!uploadResult ? (
                    <>
                      <button 
                        className="btn-secondary" 
                        onClick={closeUploadModal}
                        disabled={uploading}
                      >
                        Cancel
                      </button>
                      <button 
                        className="btn-primary" 
                        onClick={handleUploadFiles}
                        disabled={uploadFiles.length === 0 || uploading}
                      >
                        {uploading ? 'Uploading...' : 'Upload'}
                      </button>
                    </>
                  ) : (
                    <button 
                      className="btn-primary" 
                      onClick={closeUploadModal}
                    >
                      Done
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}
    </div>
  )
}

export default App