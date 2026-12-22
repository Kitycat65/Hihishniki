import React, { useState, useRef, useEffect } from 'react';
import logo from './assets/logo_01.png';
import './App.css';
import { motion, AnimatePresence } from 'framer-motion';
import { createPortal } from 'react-dom';
import {
  Plus,
  Paperclip,
  Code,
  SendHorizontal,
  MessageSquare,
  Trash2,
  Terminal,
  Cpu,
  Sparkles,
  Bot,
  Eye,
  Clipboard,
  Clock,
  Undo2,
  Menu,
  X,
  Copy,
  Check,
} from 'lucide-react';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
}

interface Chat {
  id: string;
  title: string;
  messages: Message[];
  createdAt: Date;
}

const PROGRAMMING_RESPONSES: Record<string, string[]> = {
  javascript: [
    `JavaScript — это мощный язык с множеством возможностей. Вот пример работы с промисами:\n\n\`\`\`javascript\n// Async/Await паттерн\nasync function fetchData(url) {\n  try {\n    const response = await fetch(url);\n    const data = await response.json();\n    return data;\n  } catch (error) {\n    console.error('Ошибка:', error.message);\n    throw error;\n  }\n}\n\n// Использование\nconst users = await fetchData('/api/users');\nconsole.log(users);\n\`\`\`\n\nКлючевые особенности JavaScript:\n- **Динамическая типизация** — типы определяются во время выполнения\n- **Прототипное наследование** — объекты наследуют от других объектов\n- **Event Loop** — асинхронная модель выполнения\n- **Замыкания** — функции запоминают своё лексическое окружение`,
  ],
  python: [
    `Python — отличный выбор для многих задач. Вот пример работы с декораторами:\n\n\`\`\`python\nimport functools\nimport time\n\ndef timer(func):\n    """Декоратор для измерения времени выполнения"""\n    @functools.wraps(func)\n    def wrapper(*args, **kwargs):\n        start = time.perf_counter()\n        result = func(*args, **kwargs)\n        elapsed = time.perf_counter() - start\n        print(f'{func.__name__} выполнился за {elapsed:.4f}с')\n        return result\n    return wrapper\n\n@timer\ndef process_data(data):\n    return [x**2 for x in data if x > 0]\n\n# Использование\nresult = process_data([-1, 2, 3, -4, 5])\nprint(result)  # [4, 9, 25]\n\`\`\`\n\nPython особенно хорош для:\n- 🐍 Скриптов и автоматизации\n- 🧠 Машинного обучения (TensorFlow, PyTorch)\n- 🌐 Веб-разработки (Django, FastAPI)\n- 📊 Анализа данных (Pandas, NumPy)`,
  ],
  react: [
    `React — популярная библиотека для создания UI. Вот пример кастомного хука:\n\n\`\`\`tsx\nimport { useState, useEffect, useCallback } from 'react';\n\ninterface UseDebounceOptions {\n  delay?: number;\n  leading?: boolean;\n}\n\nfunction useDebounce<T>(\n  value: T,\n  options: UseDebounceOptions = {}\n): T {\n  const { delay = 300, leading = false } = options;\n  const [debouncedValue, setDebouncedValue] = useState<T>(\n    leading ? value : undefined as T\n  );\n\n  useEffect(() => {\n    const timer = setTimeout(() => {\n      setDebouncedValue(value);\n    }, delay);\n\n    return () => clearTimeout(timer);\n  }, [value, delay]);\n\n  return debouncedValue;\n}\n\n// Использование в компоненте\nfunction SearchComponent() {\n  const [query, setQuery] = useState('');\n  const debouncedQuery = useDebounce(query, { delay: 500 });\n\n  useEffect(() => {\n    if (debouncedQuery) {\n      fetchResults(debouncedQuery);\n    }\n  }, [debouncedQuery]);\n\n  return <input value={query} onChange={e => setQuery(e.target.value)} />;\n}\n\`\`\`\n\nОсновные принципы React:\n- **Unidirectional Data Flow** — данные текут сверху вниз\n- **Component Composition** — маленькие компоненты → большое приложение\n- **Hooks** — переиспользуемая логика без классов\n- **Virtual DOM** — эффективное обновление интерфейса`,
  ],
  typescript: [
    `TypeScript добавляет статическую типизацию в JavaScript. Вот продвинутый пример:\n\n\`\`\`typescript\n// Utility Types и Generics\ntype DeepPartial<T> = {\n  [P in keyof T]?: T[P] extends object ? DeepPartial<T[P]> : T[P];\n};\n\ninterface ApiResponse<T> {\n  data: T;\n  status: number;\n  message: string;\n  pagination?: {\n    page: number;\n    total: number;\n    hasNext: boolean;\n  };\n}\n\n// Type-safe API клиент\nclass ApiClient {\n  async get<T>(url: string): Promise<ApiResponse<T>> {\n    const response = await fetch(url);\n    if (!response.ok) {\n      throw new ApiError(response.status, response.statusText);\n    }\n    return response.json();\n  }\n\n  async post<T, U>(url: string, body: T): Promise<ApiResponse<U>> {\n    const response = await fetch(url, {\n      method: 'POST',\n      headers: { 'Content-Type': 'application/json' },\n      body: JSON.stringify(body),\n    });\n    return response.json();\n  }\n}\n\n// Использование\ninterface User {\n  id: number;\n  name: string;\n  email: string;\n}\n\nconst api = new ApiClient();\nconst { data: users } = await api.get<User[]>('/api/users');\n\`\`\`\n\nПреимущества TypeScript:\n- ✅ Автодополнение и IntelliSense\n- ✅ Обнаружение ошибок на этапе компиляции\n- ✅ Лучшая документация через типы\n- ✅ Рефакторинг без страха`,
  ],
  algorithms: [
    `Алгоритмы — фундамент программирования. Рассмотрим бинарный поиск:\n\n\`\`\`javascript\n// Бинарный поиск — O(log n)\nfunction binarySearch(arr, target) {\n  let left = 0;\n  let right = arr.length - 1;\n\n  while (left <= right) {\n    const mid = Math.floor((left + right) / 2);\n    \n    if (arr[mid] === target) {\n      return mid; // Нашли!\n    } else if (arr[mid] < target) {\n      left = mid + 1; // Ищем правее\n    } else {\n      right = mid - 1; // Ищем левее\n    }\n  }\n  \n  return -1; // Не найдено\n}\n\n// Пример\nconst sorted = [1, 3, 5, 7, 9, 11, 13, 15];\nconsole.log(binarySearch(sorted, 7)); // 3\nconsole.log(binarySearch(sorted, 6)); // -1\n\`\`\`\n\nСложность алгоритмов:\n| Алгоритм | Время | Память |\n|----------|-------|--------|\n| Линейный поиск | O(n) | O(1) |\n| Бинарный поиск | O(log n) | O(1) |\n| Сортировка слиянием | O(n log n) | O(n) |\n| Быстрая сортировка | O(n log n) | O(log n) |\n| Хеш-таблица | O(1) avg | O(n) |`,
  ],
  database: [
    `Базы данных — основа хранения данных. Вот пример оптимизации SQL запросов:\n\n\`\`\`sql\n-- Индексы для ускорения запросов\nCREATE INDEX idx_users_email ON users(email);\nCREATE INDEX idx_orders_user_date \n  ON orders(user_id, created_at DESC);\n\n-- Оптимизированный запрос с JOIN\nSELECT \n  u.name,\n  u.email,\n  COUNT(o.id) as order_count,\n  SUM(o.total) as total_spent,\n  MAX(o.created_at) as last_order\nFROM users u\nINNER JOIN orders o ON u.id = o.user_id\nWHERE o.created_at >= NOW() - INTERVAL '30 days'\nGROUP BY u.id, u.name, u.email\nHAVING COUNT(o.id) > 5\nORDER BY total_spent DESC\nLIMIT 100;\n\n-- Использование оконных функций\nSELECT \n  name,\n  salary,\n  department,\n  RANK() OVER (PARTITION BY department ORDER BY salary DESC) as dept_rank,\n  salary - AVG(salary) OVER (PARTITION BY department) as diff_from_avg\nFROM employees;\n\`\`\`\n\nСоветы по оптимизации:\n- 📊 Используйте EXPLAIN ANALYZE для анализа запросов\n- 🔑 Создавайте индексы для часто фильтруемых колонок\n- 📦 Нормализация vs денормализация — баланс\n- 🔄 Кэширование для частых запросов`,
  ],
  git: [
    `Git — система контроля версий, которую должен знать каждый разработчик:\n\n\`\`\`bash\n# Полезные Git команды\n\n# Интерактивный rebase для чистой истории\ngit rebase -i HEAD~5\n\n# Cherry-pick конкретного коммита\ngit cherry-pick abc1234\n\n# Stash с сообщением\ngit stash push -m "WIP: feature auth"\n\n# Поиск в истории\ngit log --all --grep="fix"\ngit log -p -S "functionName"\n\n# Отмена последнего коммита (сохраняя изменения)\ngit reset --soft HEAD~1\n\n# Создание тега\ngit tag -a v1.0.0 -m "Release v1.0.0"\n\`\`\`\n\nGit Flow:\n- \`main\` — продакшн\n- \`develop\` — разработка\n- \`feature/*\` — новые фичи\n- \`hotfix/*\` — срочные исправления\n- \`release/*\` — подготовка релиза\n\n💡 **Совет**: Пишите осмысленные сообщения коммитов:\n- ✅ "fix: resolve race condition in auth middleware"\n- ❌ "fix bug"`,
  ],
  default: [
    `Отличный вопрос! Давайте разберёмся подробнее.\n\nПрограммирование — это не просто написание кода, это **решение задач** с помощью вычислений. Вот несколько ключевых принципов:\n\n\`\`\`\n1. SOLID принципы:\n   S - Single Responsibility (единственная ответственность)\n   O - Open/Closed (открыт/закрыт)\n   L - Liskov Substitution (подстановка Лисков)\n   I - Interface Segregation (разделение интерфейсов)\n   D - Dependency Inversion (инверсия зависимостей)\n\`\`\`\n\n\`\`\`javascript\n// Пример: Single Responsibility Principle\n// ❌ Плохо — класс делает всё\nclass UserManager {\n  validateUser(user) { /* ... */ }\n  saveToDatabase(user) { /* ... */ }\n  sendEmail(user) { /* ... */ }\n}\n\n// ✅ Хорошо — каждая ответственность в своём классе\nclass UserValidator {\n  validate(user) { /* ... */ }\n}\n\nclass UserRepository {\n  save(user) { /* ... */ }\n}\n\nclass EmailService {\n  sendWelcome(user) { /* ... */ }\n}\n\`\`\`\n\nЗадавайте конкретные вопросы — я помогу с:\n- 🖥️ Написанием и отладкой кода\n- 🏗️ Архитектурными решениями\n- 📚 Изучением новых технологий\n- 🐛 Поиском и исправлением багов\n- ⚡ Оптимизацией производительности`,
  ],
};

function getAIResponse(userMessage: string): string {
  const lower = userMessage.toLowerCase();

  if (lower.includes('javascript') || lower.includes('js ') || lower.includes('js.') || lower.includes('node')) {
    return PROGRAMMING_RESPONSES.javascript[0];
  }
  if (lower.includes('python') || lower.includes('питон') || lower.includes('пайтон')) {
    return PROGRAMMING_RESPONSES.python[0];
  }
  if (lower.includes('react') || lower.includes('хук') || lower.includes('hook') || lower.includes('компонент')) {
    return PROGRAMMING_RESPONSES.react[0];
  }
  if (lower.includes('typescript') || lower.includes('ts ') || lower.includes('тип')) {
    return PROGRAMMING_RESPONSES.typescript[0];
  }
  if (lower.includes('алгоритм') || lower.includes('структур данных') || lower.includes('сортировк') || lower.includes('поиск')) {
    return PROGRAMMING_RESPONSES.algorithms[0];
  }
  if (lower.includes('sql') || lower.includes('баз данн') || lower.includes('database') || lower.includes('запрос') || lower.includes('таблиц')) {
    return PROGRAMMING_RESPONSES.database[0];
  }
  if (lower.includes('git') || lower.includes('коммит') || lower.includes('ветк') || lower.includes('merge') || lower.includes('rebase')) {
    return PROGRAMMING_RESPONSES.git[0];
  }

  return PROGRAMMING_RESPONSES.default[0];
}

function generateId(): string {
  return Math.random().toString(36).substr(2, 9);
}

function formatMessageContent(content: string): React.ReactNode {
  const parts = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="space-y-3">
      {parts.map((part, index) => {
        if (part.startsWith('```') && part.endsWith('```')) {
          const codeContent = part.slice(3, -3);
          const firstLine = codeContent.split('\n')[0];
          const language = firstLine.trim() || 'code';
          const code = codeContent.includes('\n')
            ? codeContent.split('\n').slice(1).join('\n')
            : codeContent;

          return <CodeBlock key={index} code={code.trim()} language={language} />;
        }

        return (
          <div key={index} className="whitespace-pre-wrap">
            {part.split('\n').map((line, lineIndex) => {
              // Bold text
              const formattedLine = line.replace(/\*\*(.*?)\*\*/g, '<strong class="text-devora-200">$1</strong>');
              // Inline code
              const withCode = formattedLine.replace(/`([^`]+)`/g, '<code class="bg-devora-700 px-1.5 py-0.5 rounded text-neon-green text-sm">$1</code>');

              return (
                <span key={lineIndex}>
                  <span dangerouslySetInnerHTML={{ __html: withCode }} />
                  {lineIndex < part.split('\n').length - 1 && <br />}
                </span>
              );
            })}
          </div>
        );
      })}
    </div>
  );
}

function CodeBlock({ code, language }: { code: string; language: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="rounded-lg overflow-hidden border border-code-border">
      <div className="flex items-center justify-between px-4 py-2 bg-devora-700/50">
        <span className="text-xs text-devora-200 font-mono">{language}</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1 text-xs text-devora-200 hover:text-white transition-colors"
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
          {copied ? 'Скопировано' : 'Копировать'}
        </button>
      </div>
      <pre className="code-block !border-0 !rounded-none !p-4 text-sm">
        <code className="text-gray-300">{code}</code>
      </pre>
    </div>
  );
}

function TypingIndicator() {
  return (
    <div className="flex items-center gap-2 p-4">
      <div className="flex items-center gap-1 bg-devora-700 rounded-full px-4 py-2">
        <div className="w-2 h-2 bg-devora-400 rounded-full typing-dot"></div>
        <div className="w-2 h-2 bg-devora-400 rounded-full typing-dot"></div>
        <div className="w-2 h-2 bg-devora-400 rounded-full typing-dot"></div>
      </div>
    </div>
  );
}

function Particles() {
  const particles = Array.from({ length: 20 }, (_, i) => ({
    id: i,
    left: Math.random() * 100,
    delay: Math.random() * 6,
    duration: 4 + Math.random() * 4,
  }));

  return (
    <div className="fixed inset-0 pointer-events-none overflow-hidden z-0">
      {particles.map((p) => (
        <div
          key={p.id}
          className="particle"
          style={{
            left: `${p.left}%`,
            bottom: '-10px',
            animationDelay: `${p.delay}s`,
            animationDuration: `${p.duration}s`,
          }}
        />
      ))}
    </div>
  );
}

export default function App() {
  const [chats, setChats] = useState<Chat[]>([
    {
      id: generateId(),
      title: 'Новый чат',
      messages: [],
      createdAt: new Date(),
    },
  ]);
  const [activeChatId, setActiveChatId] = useState(chats[0].id);
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [showLanding, setShowLanding] = useState(true);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [taskTitle, setTaskTitle] = useState('');
  const [targetPage, setTargetPage] = useState('');
  const [taskChanges, setTaskChanges] = useState('');
  const [expectedResult, setExpectedResult] = useState('');
  const [acceptanceCriteria, setAcceptanceCriteria] = useState('');
  const [openQuestions, setOpenQuestions] = useState('');
  const [confirmed, setConfirmed] = useState(false);

  const [showResult, setShowResult] = useState(false);

  const [resultTab, setResultTab] = useState<'code' | 'preview'>('code');

  const [selectedFile, setSelectedFile] = useState<'html' | 'css'>('html');

  const [rejectComment, setRejectComment] = useState('');

  const [hasResult, setHasResult] = useState(false);

  const isFormValid =
    taskTitle.trim() !== '' &&
    targetPage.trim() !== '' &&
    taskChanges.trim() !== '' &&
    expectedResult.trim() !== '' &&
    acceptanceCriteria.trim() !== '' &&
    openQuestions.trim() === '';

  const canSubmit = isFormValid && confirmed;

  const activeChat = chats.find((c) => c.id === activeChatId) || chats[0];

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeChat.messages, isTyping]);

  const createNewChat = () => {
    const newChat: Chat = {
      id: generateId(),
      title: 'Новый чат',
      messages: [],
      createdAt: new Date(),
    };
    setChats([newChat, ...chats]);
    setActiveChatId(newChat.id);
    setShowLanding(false);
  };

  const deleteChat = (chatId: string) => {
    const filtered = chats.filter((c) => c.id !== chatId);
    if (filtered.length === 0) {
      const newChat: Chat = {
        id: generateId(),
        title: 'Новый чат',
        messages: [],
        createdAt: new Date(),
      };
      setChats([newChat]);
      setActiveChatId(newChat.id);
    } else {
      setChats(filtered);
      if (chatId === activeChatId) {
        setActiveChatId(filtered[0].id);
      }
    }
  };

  const sendMessage = async (text?: string) => {
    const messageText = text || input.trim();
    if (!messageText) return;

    setShowLanding(false);

    const userMessage: Message = {
      id: generateId(),
      role: 'user',
      content: messageText,
      timestamp: new Date(),
    };

    setChats((prev) =>
      prev.map((chat) => {
        if (chat.id === activeChatId) {
          const updatedMessages = [...chat.messages, userMessage];
          const title = chat.messages.length === 0
            ? messageText.slice(0, 40) + (messageText.length > 40 ? '...' : '')
            : chat.title;
          return { ...chat, messages: updatedMessages, title };
        }
        return chat;
      })
    );

    setInput('');
    setIsTyping(true);

    // Simulate AI thinking time
    await new Promise((resolve) => setTimeout(resolve, 1000 + Math.random() * 1500));

    const aiResponse: Message = {
      id: generateId(),
      role: 'assistant',
      content: getAIResponse(messageText),
      timestamp: new Date(),
    };

    setChats((prev) =>
      prev.map((chat) => {
        if (chat.id === activeChatId) {
          return { ...chat, messages: [...chat.messages, aiResponse] };
        }
        return chat;
      })
    );

    setIsTyping(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const beforeCode = [
    '<article class="course-card">',
    '  <h3>Основы веб-дизайна</h3>',
    '  <p>Практический курс по интерфейсам.</p>',
    '  <a href="form.html" class="btn-link">Записаться</a>',
    '</article>'
  ];

  const afterCode = [
    '<article class="course-card">',
    '  <h3>Основы веб-дизайна</h3>',
    '  <p>Практический курс по интерфейсам.</p>',
    '  <a href="form.html" class="btn-cta-accent">Записаться онлайн</a>',
    '</article>'
  ];

  const afterCss = [
    '.btn-cta-accent {',
    '  background: #ff9d24;',
    '  color: #15110c;',
    '  padding: 12px 20px;',
    '  border-radius: 8px;',
    '}'
  ];

  return (
    <div className="flex h-screen overflow-hidden">
      <Particles />

      {/* Sidebar */}
      <AnimatePresence>
        {sidebarOpen && (
          <motion.aside
            initial={{ x: -300, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: -300, opacity: 0 }}
            transition={{ type: 'spring', damping: 25 }}
            className="sidebar"
          >
            {/* Logo */}
            <div className="sidebar-logo">
              <div className="sidebar-logo-icon">
                <Bot size={24} />
              </div>

              <div>
                <h1>ХИХИ<span>ШНИКИ</span></h1>
                <p>AI для разработчиков</p>
              </div>
            </div>

            {/* New Chat */}
            <button
              className="new-chat-button"
              onClick={createNewChat}
            >
              <Plus size={18} />
              Новый чат
            </button>

            {/* Chat List */}
            <div className="chat-list">
              {chats.map((chat) => (
                <div
                  key={chat.id}
                  className={`chat-item ${
                    chat.id === activeChatId ? 'active' : ''
                  }`}
                  onClick={() => {
                    setActiveChatId(chat.id);
                    setShowLanding(chat.messages.length === 0);
                  }}
                >
                  <MessageSquare size={15} />

                  <span className="chat-title">
                    {chat.title}
                  </span>

                  <button
                    className="delete-chat-button"
                    onClick={(e) => {
                      e.stopPropagation();
                      deleteChat(chat.id);
                    }}
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              ))}
            </div>
          </motion.aside>
        )}
      </AnimatePresence>

      {/* Main Content */}
      <main className="flex-1 flex flex-col relative z-10">
        {/* Header */}
        <header className="app-header">
          <div className="header-left">

            <div className="header-logo">
              <Bot size={24} />
              <span>ХИХИ<b>ШНИКИ</b></span>
            </div>
          </div>

          <div className="header-right">

            <button
              className="header-button"
              disabled={!hasResult}
              onClick={() => setShowResult(true)}
            >
              <Eye size={14} />
              Открыть последнюю правку
            </button>

            <button className="header-button">
              <Clipboard size={14} />
              Ручной агент
            </button>

            <button className="header-button">
              <Clock size={14} />
              Журнал
            </button>

            <button className="header-button" disabled>
              <Undo2 size={14} />
              Откатить
            </button>

          </div>
        </header>

        <div className={`workspace ${!showLanding ? 'workspace-active' : ''}`}>
          <section className="chat-panel">
        {/* Messages / Landing */}
        <div className="flex-1 overflow-y-auto">
          {showLanding ? (
            <LandingView />
          ) : (
            <div className="max-w-4xl mx-auto px-4 py-6 space-y-6">
              {activeChat.messages.map((message) => (
                <motion.div
                  key={message.id}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3 }}
                  className={`flex gap-3 ${
                    message.role === 'user' ? 'justify-end' : 'justify-start'
                  }`}
                >
                  {message.role === 'assistant' && (
                    <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-devora-400 to-neon-blue flex items-center justify-center shrink-0 mt-1">
                      <Cpu size={16} className="text-white" />
                    </div>
                  )}
                  <div
                    className={`max-w-[80%] rounded-2xl px-4 py-3 ${
                      message.role === 'user'
                        ? 'user-message'
                        : 'assistant-message'
                    }`}
                  >

                    <div className="message-author">
                      {message.role === 'user'
                        ? 'Заказчик'
                        : 'ХИХИШНИКИ AI'}
                    </div>

                    {message.role === 'assistant' ? (
                      formatMessageContent(message.content)
                    ) : (
                      <p className="whitespace-pre-wrap">{message.content}</p>
                    )}
                  </div>
                  {message.role === 'user' && (
                    <div className="w-8 h-8 rounded-lg bg-devora-600 flex items-center justify-center shrink-0 mt-1">
                      <Terminal size={16} className="text-devora-200" />
                    </div>
                  )}
                </motion.div>
              ))}
              {isTyping && <TypingIndicator />}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* Input Area */}
          <div className="chat-input">
            <textarea
              className="chat-textarea"
              placeholder="Скажите ХИХИШНИКУ что исправить"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
            />

            <div className="chat-toolbar">
              <button className="tool-button">
                <Plus size={18} />
              </button>

              <button className="tool-button">
                <Paperclip size={18} />
              </button>

              <button className="tool-button">
                <Code size={18} />
                Code Mode
              </button>

              <button className="send-button" onClick={() => sendMessage()} disabled={!input.trim() || isTyping}>
                <SendHorizontal size={18} />
              </button>
            </div>
          </div>
          </section>

            {!showLanding && (
              <section className="task-panel">
                <div className="task-header">
                  Карточка задачи и уточнения
                </div>

                <div className="task-form">

                  {/* Уведомление о состоянии карточки */}
                  <div className={`task-notice ${
                    canSubmit ? 'notice-success' : 'notice-warning'
                  }`}>
                    {canSubmit
                      ? '✅ Карточка подтверждена человеком и готова к передаче ИИ-агенту.'
                      : isFormValid
                        ? 'ℹ️ Все поля заполнены. Поставьте галочку подтверждения ниже, чтобы разблокировать запуск.'
                        : 'ℹ️ Заполните все обязательные поля и закройте открытые вопросы.'
                    }
                  </div>

                  {/* Название задачи и целевая страница */}
                  <div className="task-row">

                    <div className="task-field">
                      <label>
                        Название задачи
                        <span>*</span>
                      </label>

                      <input
                        required
                        placeholder="Введите название задачи"
                        value={taskTitle}
                        onChange={(e) => {
                          setTaskTitle(e.target.value);
                          setConfirmed(false);
                        }}
                      />
                    </div>

                    <div className="task-field">
                      <label>
                        Целевая страница
                        <span>*</span>
                      </label>

                      <input
                        required
                        placeholder="site/index.html"
                        value={targetPage}
                        onChange={(e) => {
                          setTargetPage(e.target.value);
                          setConfirmed(false);
                        }}
                      />
                    </div>

                  </div>

                  {/* Что изменить */}
                  <div className="task-field">
                    <label>
                      Что изменить
                      <span>*</span>
                    </label>

                    <textarea
                      required
                      placeholder="Опишите изменения"
                      value={taskChanges}
                      onChange={(e) => {
                        setTaskChanges(e.target.value);
                        setConfirmed(false);
                      }}
                    />
                  </div>

                  {/* Результат и критерий приёмки */}
                  <div className="task-row">

                    <div className="task-field">
                      <label>
                        Ожидаемый результат
                        <span>*</span>
                      </label>

                      <textarea
                        required
                        placeholder="Опишите результат"
                        value={expectedResult}
                        onChange={(e) => {
                          setExpectedResult(e.target.value);
                          setConfirmed(false);
                        }}
                      />
                    </div>

                    <div className="task-field">
                      <label>
                        Критерий приёмки (хотя бы один)
                        <span>*</span>
                      </label>

                      <textarea
                        required
                        placeholder="Условия выполнения задачи"
                        value={acceptanceCriteria}
                        onChange={(e) => {
                          setAcceptanceCriteria(e.target.value);
                          setConfirmed(false);
                        }}
                      />
                    </div>

                  </div>

                  {/* Открытые вопросы */}
                  <div className="task-field">
                    <label>
                      Открытые вопросы (должно быть пусто перед запуском)
                    </label>

                    <textarea
                      placeholder="Оставьте пустым, если все вопросы уточнены..."
                      value={openQuestions}
                      onChange={(e) => {
                        setOpenQuestions(e.target.value);
                        setConfirmed(false);
                      }}
                    />
                  </div>

                  {/* Подтверждение и кнопка */}
                  <div className="task-footer">

                    <label className="task-confirm">
                      <input
                        type="checkbox"
                        checked={confirmed}
                        disabled={!isFormValid}
                        onChange={(e) => setConfirmed(e.target.checked)}
                      />

                      <span>
                        Я проверил(а) карточку задачи и подтверждаю
                        передачу агенту
                      </span>
                    </label>

                    <button
                      className="task-submit"
                      disabled={!canSubmit}
                      onClick={() => {
                        if (!canSubmit) return;

                        setResultTab('code');
                        setSelectedFile('html');
                        setRejectComment('');
                        setHasResult(true);
                        setShowResult(true);
                      }}
                    >
                    Передать агенту
                    </button>

                  </div>

                </div>
              </section>
            )}
          </div>

          {/* Agent Result Modal */}
          {showResult && createPortal(
            <div
              className="result-overlay"
              onClick={() => setShowResult(false)}
            >
              <div
                className="result-modal"
                role="dialog"
                aria-modal="true"
                aria-label="Результат работы агента"
                onClick={(e) => e.stopPropagation()}
              >

                {/* Заголовок окна */}
                <div className="result-header">
                  <span>
                    🔍 Результат работы агента — Задача #T1 (Попытка #1)
                  </span>

                  <button
                    className="result-close"
                    aria-label="Закрыть окно"
                    onClick={() => setShowResult(false)}
                  >
                    ×
                  </button>
                </div>

                {/* Переключатели */}
                <div className="result-toolbar">

                  <div className="result-tabs">

                    <button
                      className={resultTab === 'code' ? 'active' : ''}
                      onClick={() => setResultTab('code')}
                    >
                      {'</>'} Код: Было / Стало
                    </button>

                    <button
                      className={resultTab === 'preview' ? 'active' : ''}
                      onClick={() => setResultTab('preview')}
                    >
                      👁 Предпросмотр сайта
                    </button>

                  </div>

                  <div className="result-files">

                    <button
                      className={selectedFile === 'html' ? 'active' : ''}
                      onClick={() => setSelectedFile('html')}
                    >
                      catalog.html (+1 / -1)
                    </button>

                    <button
                      className={selectedFile === 'css' ? 'active' : ''}
                      onClick={() => setSelectedFile('css')}
                    >
                      style.css (+6 / -0)
                    </button>

                  </div>

                </div>

                {/* Содержимое окна */}
                <div className="result-content">

                  {resultTab === 'code' ? (

                    <>
                      {/* Старый код */}
                      <div className="result-column">

                        <div className="result-column-title">
                          БЫЛО (Рабочая версия)
                        </div>

                        <div className="result-code">

                          {selectedFile === 'html' ? (
                            beforeCode.map((line, index) => (
                              <div
                                key={index}
                                className={`code-line ${
                                  index === 3 ? 'code-removed' : ''
                                }`}
                              >
                                <span className="line-number">
                                  {index + 38}
                                </span>

                                <code>
                                  {index === 3 ? '- ' : '  '}
                                  {line}
                                </code>
                              </div>
                            ))
                          ) : (
                            <div className="empty-code">
                              Новые стили отсутствуют
                            </div>
                          )}

                        </div>
                      </div>

                      {/* Новый код */}
                      <div className="result-column">

                        <div className="result-column-title">
                          СТАЛО (Предложение агента)
                        </div>

                        <div className="result-code">

                          {(selectedFile === 'html'
                            ? afterCode
                            : afterCss
                          ).map((line, index) => (

                            <div
                              key={index}
                              className={`code-line ${
                                selectedFile === 'css' || index === 3
                                  ? 'code-added'
                                  : ''
                              }`}
                            >
                              <span className="line-number">
                                {selectedFile === 'html'
                                  ? index + 38
                                  : index + 1}
                              </span>

                              <code>
                                {selectedFile === 'css' || index === 3
                                  ? '+ '
                                  : '  '}
                                {line}
                              </code>
                            </div>

                          ))}

                        </div>
                      </div>
                    </>

                  ) : (

                    <>
                      {/* Предпросмотр старого сайта */}
                      <div className="result-column preview-column">

                        <div className="result-column-title">
                          БЫЛО • Рабочая копия
                        </div>

                        <iframe
                          title="Сайт до изменений"
                          sandbox=""
                          srcDoc={`
                            <h3>Основы веб-дизайна</h3>
                            <p>Практический курс по интерфейсам.</p>
                            <a>Записаться</a>
                          `}
                        />

                      </div>

                      {/* Предпросмотр нового сайта */}
                      <div className="result-column preview-column">

                        <div className="result-column-title">
                          СТАЛО • Предпросмотр правки
                        </div>

                        <iframe
                          title="Сайт после изменений"
                          sandbox=""
                          srcDoc={`
                            <h3>Основы веб-дизайна</h3>
                            <p>Практический курс по интерфейсам.</p>
                            <button style="
                              background: orange;
                              padding: 12px 20px;
                              border: none;
                              border-radius: 8px;
                            ">
                              Записаться онлайн
                            </button>
                          `}
                        />

                      </div>
                    </>

                  )}

                </div>

                {/* Нижняя панель */}
                <div className="result-footer">

                  <input
                    placeholder="Комментарий при отклонении..."
                    value={rejectComment}
                    onChange={(e) => setRejectComment(e.target.value)}
                  />

                  <button
                    className="result-reject"
                    disabled={!rejectComment.trim()}
                    onClick={() => {
                      console.log('Правка отклонена:', rejectComment);
                      setShowResult(false);
                    }}
                  >
                    ✕ Отклонить с комментарием
                  </button>

                  <button
                    className="result-accept"
                    onClick={() => {
                      console.log('Правка принята');
                      setShowResult(false);
                    }}
                  >
                    ✓ Принять правку
                  </button>

                </div>

                  </div>
                </div>,
                document.body
              )}
      </main>
    </div>
  );
}

function LandingView() {
  return (
    <div className="flex flex-col items-center justify-center h-full px-4 py-12">
      <motion.div
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.5 }}
        className="text-center mb-10"
      >
        <img src={logo} alt="Logo" className="w-150 h-150 flex items-center justify-center mx-auto mb-6" />
      </motion.div>
    </div>
  );
}

