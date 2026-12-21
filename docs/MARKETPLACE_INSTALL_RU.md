# Установка из GitHub Plugin Marketplace

Импорт выполняет администратор ChatGPT workspace. Доступность пунктов интерфейса зависит от типа аккаунта, workspace и назначенной роли.

Используйте точные значения:

Source: `https://github.com/gipsy-teapsy/project-bootstrap`

Branch: `main`

Path: `<blank>`

`<blank>` означает: оставьте поле Path пустым, потому что `.agents/plugins/marketplace.json` находится в корне repository.

## Импорт Plugin

1. Откройте **Admin → Plugins**.
2. Выберите **Add → Import marketplace**.
3. Вставьте Source из блока выше.
4. Укажите Branch `main`.
5. Оставьте Path пустым; имя manifest вводить не нужно.
6. Нажмите **Import marketplace** и при запросе разрешите GitHub-доступ.
7. Откройте Import results и убедитесь, что появился **Project Bootstrap**.
8. Откройте plugin и настройте workspace installation policy для нужных ролей.
9. Установите **Project Bootstrap** из Plugins Directory и проверяйте его в новом чате.

Marketplace policy в repository задаёт `AVAILABLE` и `ON_INSTALL`, но при GitHub workspace import итоговые workspace policies настраивает администратор.

## Cloud Manager в ChatGPT Project

Это отдельный способ доставки того же Manager contract для ChatGPT Project, где нельзя полагаться на прямую доступность Plugin Skills.

Для one-off use или тестирования прикрепите [CHATGPT_CLOUD_MANAGER.md](../plugins/project-bootstrap/docs/CHATGPT_CLOUD_MANAGER.md) прямо к отдельному conversation и попросите чат использовать его как Manager contract.

Для продолжающейся работы через ChatGPT Project:

1. Создайте ChatGPT Project.
2. Скачайте [CHATGPT_CLOUD_MANAGER.md](../plugins/project-bootstrap/docs/CHATGPT_CLOUD_MANAGER.md) из опубликованной версии.
3. Добавьте этот файл как источник Project.
4. Скопируйте только короткий activation stub из раздела **Project Instructions** artifact в Project Instructions.
5. Начните описывать проект обычными словами на своём языке.

Для одного чата прикрепите файл. Для нескольких чатов одного проекта удобно добавить его в источники проекта. В Project Instructions достаточно короткого блока. Cloud Manager выполняет роль Manager, а техническая работа остаётся в рабочей среде.

## Обновление

**При переходе с 0.2.1 на 0.2.4** сохраняются проекты, документы, прежние технические имена Skills и снимки Master. Можно продолжать использовать Master. Отдельная роль State доступна по желанию. Обновление плагина не переносит разрешения из прежних разговоров.

- **ChatGPT workspace.** В меню **Admin → Plugins → Marketplaces** выберите существующий источник **Project Bootstrap** и нажмите **Sync now**. Проверьте результат синхронизации, затем обновите установленный плагин, если это предлагается. Откройте новый чат и проверьте версию 0.2.4.
- **Codex.** Обновите существующий источник `gipsy-project-bootstrap` и установленный **Project Bootstrap**. В новом чате из корня своего проекта проверьте версию и источник навыков. Для локальной копии и CLI см. [руководство по обновлению](../plugins/project-bootstrap/docs/USER_GUIDE_RU.md#83-обновление-и-статус-версии).

- **ChatGPT Project или отдельный чат.** Замените загруженный [CHATGPT_CLOUD_MANAGER.md](../plugins/project-bootstrap/docs/CHATGPT_CLOUD_MANAGER.md) файлом версии 0.2.4. Для отдельного чата прикрепите новый файл. Короткий блок Project Instructions совпадает с 0.2.1. Если он уже используется без изменений, повторять настройку не требуется.

## Ограничения текущей версии

Публичная бета 0.2.4 от 21 декабря 2026 года включает четыре роли и отдельный Transfer. В ней нет MCP, Apps, OAuth или backend. Доступность Skills зависит от клиента и действующих настроек. Синхронизация источника и обновление установленной копии проверяются отдельно.

**История проверок.** Владелец подтвердил отдельные проверки 0.2.1 по выбору формата Cloud, языку документов Transfer по умолчанию и по явному запросу, повторному переносу и точности путей. На первой внутренней сборке 0.2.2 все четыре получателя продолжили работу по двум документам. В многотемном примере потерялось имя схемы, а при чтении в вывод инструмента попало учебное значение. Владелец и Manager приняли внутренний этап 0.2.2 с ограничениями. На исправленной редакции в двух реальных переносах сохранено по 165 из 166 опубликованных позиций. Последующее изменение выдачи ссылок отдельно на модели не проверялось. Эти результаты не гарантируют отображение Writing Blocks во всех клиентах или полноту приватного оригинала.

Пять подписей в метаданных выпуска — `Project Bootstrap: Manager`, `Project Bootstrap: Master`, `Project Bootstrap: Task`, `Project Bootstrap: State` и `Project Bootstrap: Transfer`. Интерфейс может показывать их по-разному. [Результаты и ограничения проверок](TESTING.md#public-release-024) относятся к указанным версиям и условиям.
