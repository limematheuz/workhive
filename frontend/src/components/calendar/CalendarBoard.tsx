"use client";

import { RefObject } from "react";
import FullCalendar, { type CalendarRef } from "@fullcalendar/react";
import themePlugin from "@fullcalendar/react/themes/classic";
import "@fullcalendar/react/skeleton.css";
import "@fullcalendar/react/themes/classic/theme.css";
import "@fullcalendar/react/themes/classic/palette.css";
import dayGridPlugin from "@fullcalendar/react/daygrid";
import interactionPlugin from "@fullcalendar/react/interaction";
import timeGridPlugin from "@fullcalendar/react/timegrid";
import type {
    DatesSetInfo,
    EventClickInfo,
    EventDropInfo,
    EventInput,
    EventResizeDoneInfo,
} from "@fullcalendar/react";
import esLocale from "@fullcalendar/react/locales/es";

import {
    CalendarEventContent,
} from "./CalendarEventContent";

type CalendarBoardProps = {
    calendarRef: RefObject<CalendarRef | null>;
    calendarView: string;
    locale: string;
    canEdit: boolean;
    events: EventInput[];
    onDatesSet: (arg: DatesSetInfo) => void;
    onEventClick: (eventInfo: EventClickInfo) => void;
    onEventDrop: (arg: EventDropInfo) => void;
    onEventResize: (arg: EventResizeDoneInfo) => void;
};

export function CalendarBoard({
    calendarRef,
    calendarView,
    locale,
    canEdit,
    events,
    onDatesSet,
    onEventClick,
    onEventDrop,
    onEventResize,
}: CalendarBoardProps) {
    return (
        <div className="workhive-fullcalendar">
            <FullCalendar
                ref={calendarRef}
                plugins={[themePlugin, timeGridPlugin, dayGridPlugin, interactionPlugin]}
                initialView={calendarView}
                locale={locale === "es" ? esLocale : "en"}
                firstDay={1}
                headerToolbar={false}
                allDaySlot
                nowIndicator
                editable={canEdit}
                eventStartEditable={canEdit}
                eventDurationEditable={canEdit}
                eventResizableFromStart={canEdit}
                slotMinTime="00:00:00"
                slotMaxTime="24:00:00"
                slotDuration="00:30:00"
                slotHeaderInterval="01:00"
                dayHeaderClass="workhive-calendar-day-header"
                slotHeaderClass="workhive-calendar-slot-header"
                slotLaneClass="workhive-calendar-slot"
                nowIndicatorLineClass="workhive-calendar-now-indicator"
                viewClass="workhive-calendar-view"
                scrollTime="08:00:00"
                height="auto"
                expandRows
                dayMaxEvents={false}
                eventMaxStack={50}
                slotEventOverlap={false}
                events={events}
                datesSet={onDatesSet}
                eventContent={(eventInfo) => <CalendarEventContent eventInfo={eventInfo} />}
                eventClass={(arg) => {
                    const end = arg.event.end ?? arg.event.start;
                    if (end && end.getTime() < Date.now()) {
                        return "workhive-calendar-item workhive-calendar-event-past";
                    }
                    return "workhive-calendar-item";
                }}
                eventClick={onEventClick}
                eventDrop={onEventDrop}
                eventResize={onEventResize}
            />
        </div>
    );
}
