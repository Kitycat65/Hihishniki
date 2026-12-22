import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Send,
  Plus,
  MessageSquare,
  Trash2,
  Code2,
  Terminal,
  Cpu,
  Database,
  Globe,
  Sparkles,
  Menu,
  X,
  Copy,
  Check,
  Zap,
  BookOpen,
  GitBranch,
  Bug,
  Layers,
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

const SUGGESTIONS = [
  { icon: Code2, text: 'Объясни замыкания в JavaScript', color: 'text-yellow-400' },
  { icon: GitBranch, text: 'Как работает Git rebase?', color: 'text-orange-400' },
  { icon: Database, text: 'Оптимизация SQL запросов', color: 'text-blue-400' },
  { icon: Bug, text: 'Дебаг алгоритмов', color: 'text-red-400' },
  { icon: Layers, text: 'Архитектурные паттерны', color: 'text-green-400' },
  { icon: Zap, text: 'React хуки и оптимизация', color: 'text-purple-400' },
];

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
  const inputRef = useRef<HTMLTextAreaElement>(null);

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

  return (
    <div className="flex h-screen bg-devora-900 overflow-hidden">
      <Particles />

      {/* Sidebar */}
      <AnimatePresence>
        {sidebarOpen && (
          <motion.aside
            initial={{ x: -300, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: -300, opacity: 0 }}
            transition={{ type: 'spring', damping: 25 }}
            className="w-72 bg-devora-800 border-r border-devora-700 flex flex-col z-20 relative"
          >
            {/* Logo */}
            <div className="p-4 border-b border-devora-700">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-devora-400 to-neon-blue flex items-center justify-center">
                  <Cpu size={20} className="text-white" />
                </div>
                <div>
                  <h1 className="text-xl font-bold gradient-text">Devora</h1>
                  <p className="text-xs text-devora-200">AI для разработчиков</p>
                </div>
              </div>
            </div>

            {/* New Chat Button */}
            <div className="p-3">
              <button
                onClick={createNewChat}
                className="w-full flex items-center gap-2 px-4 py-3 rounded-xl bg-devora-700 hover:bg-devora-600 border border-devora-600 hover:border-devora-400 transition-all duration-200 text-sm"
              >
                <Plus size={16} className="text-devora-300" />
                <span>Новый чат</span>
              </button>
            </div>

            {/* Chat List */}
            <div className="flex-1 overflow-y-auto px-3 space-y-1">
              {chats.map((chat) => (
                <div
                  key={chat.id}
                  className={`group flex items-center gap-2 px-3 py-2.5 rounded-lg cursor-pointer transition-all duration-200 ${
                    chat.id === activeChatId
                      ? 'bg-devora-600 border border-devora-500'
                      : 'hover:bg-devora-700/50'
                  }`}
                  onClick={() => {
                    setActiveChatId(chat.id);
                    setShowLanding(chat.messages.length === 0);
                  }}
                >
                  <MessageSquare size={14} className="text-devora-300 shrink-0" />
                  <span className="text-sm truncate flex-1">{chat.title}</span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      deleteChat(chat.id);
                    }}
                    className="opacity-0 group-hover:opacity-100 text-devora-300 hover:text-red-400 transition-all"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>

            {/* Footer */}
            <div className="p-4 border-t border-devora-700">
              <div className="flex items-center gap-2 text-xs text-devora-300">
                <Sparkles size={12} className="text-devora-400" />
                <span>Devora AI v2.0</span>
              </div>
            </div>
          </motion.aside>
        )}
      </AnimatePresence>

      {/* Main Content */}
      <main className="flex-1 flex flex-col relative z-10">
        {/* Header */}
        <header className="flex items-center justify-between px-4 py-3 border-b border-devora-700 bg-devora-800/50 backdrop-blur-sm">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="p-2 rounded-lg hover:bg-devora-700 transition-colors"
            >
              {sidebarOpen ? <X size={18} /> : <Menu size={18} />}
            </button>
            <div className="flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-neon-green animate-pulse"></div>
              <span className="text-sm text-devora-200">Devora Online</span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs px-2 py-1 rounded-full bg-devora-700 text-devora-200 border border-devora-600">
              GPT-Devora
            </span>
          </div>
        </header>

        {/* Messages / Landing */}
        <div className="flex-1 overflow-y-auto">
          {showLanding ? (
            <LandingView onSuggestionClick={(text) => sendMessage(text)} />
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
                        ? 'bg-devora-400 text-white rounded-br-sm'
                        : 'bg-devora-700 border border-devora-600 rounded-bl-sm'
                    }`}
                  >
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
        <div className="border-t border-devora-700 bg-devora-800/50 backdrop-blur-sm p-4">
          <div className="max-w-4xl mx-auto">
            <div className="flex items-end gap-3 bg-devora-700 rounded-2xl border border-devora-600 focus-within:border-devora-400 transition-colors p-2">
              <textarea
                ref={inputRef}
                value={input}
                onChange={(e) => {
                  setInput(e.target.value);
                  e.target.style.height = '40px';
                  e.target.style.height = Math.min(e.target.scrollHeight, 128) + 'px';
                }}
                onKeyDown={handleKeyDown}
                placeholder="Спросите о программировании..."
                rows={1}
                className="flex-1 bg-transparent resize-none outline-none px-3 py-2 text-sm placeholder-devora-300 max-h-32"
                style={{ minHeight: '40px' }}
              />
              <button
                onClick={() => sendMessage()}
                disabled={!input.trim() || isTyping}
                className="p-2.5 rounded-xl bg-devora-400 hover:bg-devora-300 disabled:opacity-30 disabled:hover:bg-devora-400 transition-all duration-200"
              >
                <Send size={16} className="text-white" />
              </button>
            </div>
            <p className="text-center text-xs text-devora-300 mt-2">
              Devora может допускать ошибки. Проверяйте важную информацию.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}

function LandingView({ onSuggestionClick }: { onSuggestionClick: (text: string) => void }) {
  return (
    <div className="flex flex-col items-center justify-center h-full px-4 py-12">
      <motion.div
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.5 }}
        className="text-center mb-10"
      >
        <div className="w-20 h-20 rounded-2xl bg-gradient-to-br from-devora-400 via-neon-purple to-neon-blue flex items-center justify-center mx-auto mb-6 shadow-lg shadow-devora-400/20">
          <Cpu size={36} className="text-white" />
        </div>
        <h2 className="text-4xl font-bold gradient-text mb-3">Devora</h2>
        <p className="text-devora-200 text-lg">
          Ваш AI-помощник в мире программирования
        </p>
        <p className="text-devora-300 text-sm mt-2">
          Задайте вопрос о коде, алгоритмах, архитектурах и технологиях
        </p>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3, duration: 0.5 }}
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 max-w-3xl w-full"
      >
        {SUGGESTIONS.map((suggestion, index) => (
          <motion.button
            key={index}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.4 + index * 0.1 }}
            onClick={() => onSuggestionClick(suggestion.text)}
            className="flex items-center gap-3 p-4 rounded-xl bg-devora-700/50 border border-devora-600 hover:border-devora-400 hover:bg-devora-700 transition-all duration-200 text-left group"
          >
            <suggestion.icon size={18} className={`${suggestion.color} shrink-0 group-hover:scale-110 transition-transform`} />
            <span className="text-sm text-devora-100">{suggestion.text}</span>
          </motion.button>
        ))}
      </motion.div>

      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 1 }}
        className="mt-10 flex items-center gap-6 text-devora-300 text-xs"
      >
        <div className="flex items-center gap-2">
          <BookOpen size={14} />
          <span>Знание 50+ языков</span>
        </div>
        <div className="flex items-center gap-2">
          <Globe size={14} />
          <span>Актуальные технологии</span>
        </div>
        <div className="flex items-center gap-2">
          <Zap size={14} />
          <span>Мгновенные ответы</span>
        </div>
      </motion.div>
    </div>
  );
}
