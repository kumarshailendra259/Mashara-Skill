import React, { useMemo, useState } from "react";
import { Check, ChevronsUpDown, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList,
} from "@/components/ui/command";

// Searchable employee picker reused across every HRMS screen.
export const StaffPicker = ({ staff = [], value, onChange, placeholder = "Select employee",
  disabled, allowClear = true, testId = "staff-picker", exclude = [] }) => {
  const [open, setOpen] = useState(false);
  const options = useMemo(
    () => staff.filter((s) => !exclude.includes(s.id)),
    [staff, exclude],
  );
  const selected = staff.find((s) => s.id === value);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" role="combobox" disabled={disabled}
          className="w-full justify-between h-9 font-normal" data-testid={testId}>
          <span className={selected ? "" : "text-[var(--muted)]"}>
            {selected ? `${selected.name}${selected.employee_code ? ` · ${selected.employee_code}` : ""}` : placeholder}
          </span>
          <span className="flex items-center gap-1">
            {allowClear && value && (
              <X size={14} className="opacity-60 hover:opacity-100"
                onClick={(e) => { e.stopPropagation(); onChange(null); }} data-testid={`${testId}-clear`} />
            )}
            <ChevronsUpDown size={14} className="opacity-50" />
          </span>
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[320px] p-0" align="start">
        <Command>
          <CommandInput placeholder="Search name or code…" data-testid={`${testId}-search`} />
          <CommandList>
            <CommandEmpty>No employee found</CommandEmpty>
            <CommandGroup>
              {options.map((s) => (
                <CommandItem key={s.id} value={`${s.name} ${s.employee_code || ""} ${s.designation || ""}`}
                  onSelect={() => { onChange(s.id); setOpen(false); }}
                  data-testid={`${testId}-option-${s.id}`}>
                  <Check size={14} className={`mr-2 ${value === s.id ? "opacity-100" : "opacity-0"}`} />
                  <span className="flex flex-col">
                    <span className="text-sm">{s.name}</span>
                    <span className="text-[11px] text-[var(--muted)]">
                      {[s.employee_code, s.designation, s.department].filter(Boolean).join(" · ") || "—"}
                    </span>
                  </span>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
};

export default StaffPicker;
